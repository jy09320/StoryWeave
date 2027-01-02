"""Self-authored fixtures for the public CCv2/CCv3 formats. No external cards or runtime."""
import base64
import json
import struct
import zlib

import pytest
from fastapi import HTTPException
from sqlalchemy import event, update

from app.models import ProjectBinding
from app.services import card_import as cards
from tests.test_reading_context import auth, client


def encode(data):
    return json.dumps(data, ensure_ascii=False).encode()


def card(v=2, **data):
    return {"spec": f"chara_card_v{v}", "spec_version": f"{v}.0",
            "data": {"name": "宁舟", "description": "在海边修船。", **data}}


def chunk(name, body):
    return struct.pack(">I", len(body)) + name + body + struct.pack(">I", zlib.crc32(name + body))


def png(*blocks):
    header = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    text = b"".join(chunk(b"tEXt", key + b"\0" + value) for key, value in blocks)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + text
            + chunk(b"IDAT", zlib.compress(b"\0\x10\x20\x30")) + chunk(b"IEND", b""))


v2 = b"chara", base64.b64encode(encode(card()))
v3 = b"ccv3", base64.b64encode(encode(card(3, name="乔雨", description="北方人。")))


@pytest.mark.parametrize("version", [2, 3])
def test_card_and_embedded_book(version):
    asset = cards.parse_asset(encode(card(version, personality="谨慎", first_mes="退潮了。",
        alternate_greetings=["起风了。"], character_book={"entries": [
            {"keys": ["灯塔"], "secondary_keys": ["海雾"], "selective": True, "enabled": True,
             "constant": False, "content": "塔上有一面钟。"}]})))
    assert asset.spec == f"chara_card_v{version}" and asset.source == "json"
    assert asset.name == "宁舟"
    assert [item.kind for item in asset.items] == ["profile", "profile", "opening", "opening", "world"]
    world = asset.items[-1]
    assert world.path == "data.character_book.entries[0]" and world.enabled
    assert world.keys == ["灯塔"] and world.secondary_keys == ["海雾"] and world.condition == "and_any"
    assert world.text == "塔上有一面钟。"


@pytest.mark.parametrize("blocks", [(v2, v3), (v3, v2), (v3,)])
def test_prefer_v3_without_merging(blocks):
    asset = cards.parse_asset(png(*blocks))
    assert asset.source == "ccv3" and asset.name == "乔雨" and not asset.fallback_reason
    assert len(asset.items) == 1 and "宁舟" not in asset.model_dump_json()


@pytest.mark.parametrize("bad", [None, b"!?", v2[1], base64.b64encode(encode(card(3, name=[])))])
def test_fallback_is_visible(bad):
    blocks = [v2] if bad is None else [(b"ccv3", bad), v2]
    asset = cards.parse_asset(png(*blocks))
    assert asset.source == "chara" and "ccv3" in asset.fallback_reason
    assert asset.name == "宁舟"


def test_world_info_dictionary_and_disabled_conditions():
    asset = cards.parse_asset(encode({"entries": {
        "12": {"key": ["潮汐"], "keysecondary": ["黎明"], "selectiveLogic": 3, "content": "潮汐表。"},
        "25": {"constant": True, "disable": True, "content": "失效。"},
        "37": {"key": ["山"], "selectiveLogic": 99, "content": "未知条件。"},
    }}))
    a, b, c = asset.items
    assert asset.spec == "world_info" and a.path == "entries[12]"
    assert a.condition == "and_all" and a.keys == ["潮汐"] and a.secondary_keys == ["黎明"]
    assert b.constant and not b.enabled and not c.enabled and c.reason
    assert not any(item.conflicts for item in asset.items)


def test_neutral_world_info_options_and_unknown_activation_rules():
    entry = {"key": ["神社"], "content": "石阶。", "selective": True, "keysecondary": [],
             "uid": 3, "position": 0, "probability": 100, "useProbability": True,
             "caseSensitive": None, "matchWholeWords": None, "vectorized": False, "group": ""}
    asset = cards.parse_asset(encode({"entries": [entry, {**entry, "probability": 5}]}))
    assert asset.items[0].enabled and not asset.items[1].enabled
    assert asset.items[1].conflicts == []


def test_ignore_templates_regex_and_remote_assets():
    data = card(3, description="@@depth 2\n海浪。{{run::隐藏内容}}", system_prompt="隐藏提示",
                assets=[{"uri": "https://invalid.test/never"}], extensions={"script": "隐藏脚本"},
                character_book={"entries": [
                    {"keys": ["/(a+)+$/i"], "content": "不要触发"},
                    {"keys": ["灯塔"], "use_regex": True, "content": "也不触发"},
                    {"keys": ["夜雨"], "content": "风。", "custom_filter": 1},
                ]})
    result = cards.parse_asset(encode(data))
    raw = result.model_dump_json()
    assert all(x not in raw for x in ["隐藏", "invalid.test", "(a+)+", "@@depth"])
    assert all(x in raw for x in ["system_prompt", "extensions", "assets", "宏", "正则", "装饰器"])
    assert result.items[0].text == "海浪。" and not any(i.enabled for i in result.items[1:])


@pytest.mark.parametrize("data,field", [
    (card(1), "spec"), ({**card(), "spec_version": "3.0"}, "spec_version"),
    ({**card(), "data": []}, "data"), (card(name=" "), "name"), (card(personality=False), "personality"),
    (card(alternate_greetings=["ok", 0]), "alternate_greetings[1]"),
    (card(character_book={"entries": [{"keys": "错", "content": "风"}]}), "keys"),
    ({"entries": [{"key": ["雾"], "content": "风", "enabled": 1}]}, "enabled"),
    ({"entries": [{"key": ["雾"], "content": [], "constant": False}]}, "content"),
    ({"entries": [{"constant": "true", "content": "风"}]}, "constant"),
    ({"entries": [{"key": ["雾"], "keys": ["雨"], "content": "风"}]}, "keys"),
    ({"entries": []}, "entries"), ({"entries": [{}] * 201}, "entries"),
    ({"entries": {"not-an-id": {}}}, "entries"), (card(character_book=[]), "character_book"),
])
def test_field_errors(data, field):
    with pytest.raises(HTTPException) as exc:
        cards.parse_asset(encode(data))
    assert exc.value.status_code == 422 and field in exc.value.detail


@pytest.mark.parametrize("raw", [
    b"{", b'{"entries":[],"entries":[]}', b'{"entries":[NaN]}', b'{"entries":["\\ud800"]}',
    b"[" * 30 + b"]" * 30, png(v2)[:-1], png(v2, v2), png((b"other", b"xx")),
    png(v3).replace(b"ccv3", b"ccv2"), png((b"ccv3", b"###")), b"\x89PNG\r\n\x1a\n\xff\xff\xff\xff",
    b" " * (1024 * 1024 + 1), png((b"chara", base64.b64encode(b"x" * (1024 * 1024 + 1)))),
])
def test_reject_damaged_or_excessive_data(raw):
    with pytest.raises(HTTPException) as exc:
        cards.parse_asset(raw)
    assert exc.value.status_code in {413, 422}


@pytest.mark.asyncio
async def test_preview_is_private_read_only_and_revalidates(client, db, accounts, isolated_engine, monkeypatch):
    story = (await client.post("canon/stories", json=dict(title="潮汐记", wish="让宁舟幸存", request_id="t10a"))).json()
    pid = story["project_id"]
    raw = encode(card(description="海" * 9000, first_mes="风。", alternate_greetings=["潮来了。"]))
    writes = []

    def record(_conn, _cursor, sql, *_):
        if sql.strip().split()[0].upper() not in {"SELECT", "WITH", "SHOW"}:
            writes.append(sql.split()[0])

    async def submit(content=raw, selection=None, headers=None, **extra):
        data = {"project_id": pid, **extra}
        if selection is not None:
            data["selection"] = json.dumps(selection)
        return await client.post("canon/assets/preview", headers=headers, data=data,
                                 files={"file": ("story.json", content, "application/json")})

    def forbid(*args, **kwargs):
        pytest.fail("Preview touched a provider, queue or temporary file")

    monkeypatch.setattr("app.services.reading_jobs.enqueue", forbid)
    monkeypatch.setattr("app.services.llm_providers.get_provider", forbid)
    monkeypatch.setattr("tempfile.SpooledTemporaryFile.rollover", forbid)
    event.listen(isolated_engine.sync_engine, "before_cursor_execute", record)
    try:
        assert (await submit(headers=auth(accounts[1]))).status_code == 404
        assert (await submit(b"secret text")).status_code == 422
        assert (await submit(scope="library")).status_code == 422
        assert (await submit(b"x" * (8 * 1024 * 1024 + 1))).status_code == 413
        assert (await submit(b"x" * (9 * 1024 * 1024))).status_code == 413
        embedded = png((b"ccv3", b"?"), v2)
        assert (await submit(embedded)).json()["source"] == "chara"
        book = encode({"entries": [{"content": "停用", "disable": True, "constant": True}]})
        disabled = (await submit(book)).json()
        assert (await submit(book, {"digest": disabled["digest"], "paths": ["entries[0]"]})).status_code == 422
        response = await submit()
        assert response.status_code == 200 and "no-store" in response.headers["cache-control"]
        preview = response.json()
        assert preview["scope"] == "project" and preview["state_version"] == 0
        item = preview["items"][0]
        assert item["conflicts"] and item["original_length"] == 9000 and item["kept_length"] == 8000
        assert item["needs_consent"] and len(item["text"]) == 8000
        selection = {"digest": preview["digest"], "paths": [item["path"]], "accept_truncation": False}
        assert (await submit(selection=selection)).status_code == 422
        selection["accept_truncation"] = True
        assert (await submit(selection=selection)).status_code == 200
        assert (await submit(raw + b" ", selection)).status_code == 409
        assert (await submit(selection={**selection, "paths": ["data.system_prompt"]})).status_code == 422
        assert (await submit(selection={**selection, "paths": ["data.first_mes", "data.alternate_greetings[0]"]})).status_code == 422
        assert not writes
    finally:
        event.remove(isolated_engine.sync_engine, "before_cursor_execute", record)
    await db.execute(update(ProjectBinding).where(ProjectBinding.project_id == pid).values(state_version=1))
    await db.commit()
    assert (await submit(selection=selection)).status_code == 409


async def asset_post(client, content, project=None, selection=None, *, apply=False, headers=None):
    fields = {"project_id": project} if project else {}
    if selection:
        fields["selection"] = json.dumps(selection)
    return await client.post("canon/assets/" + ("apply" if apply else "preview"),
                             headers=headers, data=fields, files={"file": ("asset.json", encode(content))})


@pytest.mark.asyncio
async def test_create_only_apply_retry_open_and_revoke(client, db, accounts, monkeypatch):
    from sqlalchemy import select
    from app.core.config import settings
    from app.models import Chapter, ReadingJob, CanonRevision
    from app.models.reading import ReaderDraft, StoryRevision
    from app.services import reading_jobs
    from tests.test_reader_stream import Provider
    from app.services.ai_service import ai_service

    monkeypatch.setattr(settings, "OUKI_READER_ENABLED", True)
    provider = Provider()
    provider.chunks = ["宁舟放下船桨。"]

    async def config(*args):
        return dict(provider="openai", model_id="mock", api_key="test", base_url=None)

    monkeypatch.setattr(ai_service, "resolve_runtime_config", config)
    monkeypatch.setattr("app.services.llm_providers.get_provider", lambda _: provider)
    raw = card(first_mes="潮水初涨。", character_book={"entries": [{"constant": True, "content": "隐秘暗号"}]})
    res = await asset_post(client, raw)
    assert res.status_code == 200
    preview = res.json()
    paths = [i["path"] for i in preview["items"]]
    selection = dict(digest=preview["digest"], paths=paths, request_id="card-only",
                     expected_version=0, story={"title": "潮水", "wish": "让乔雨幸存，先去灯塔"},
                     visibility={p: {"audience": "everyone"} for p in paths[:2]})

    async def apply(**kw):
        return await asset_post(client, raw, selection={**selection, **kw}, apply=True)

    assert (await apply(digest="0" * 64)).status_code == 409
    assert (await apply(story={"title": "潮水", "wish": "让宁舟幸存"})).status_code == 422
    assert not await db.scalar(select(ProjectBinding))
    response = await apply()
    assert response.status_code == 200
    saved = response.json()
    pid, chapter = saved["project_id"], saved["chapter_id"]
    assert saved["state_version"] == 1 and saved["project_only"]
    assert (await apply()).json() == saved
    assert (await apply(paths=paths[:1])).status_code == 409
    assert not await db.scalar(select(ReadingJob))
    assert not await db.scalar(select(CanonRevision))
    assert not await db.scalar(select(ReaderDraft))
    assert not await db.scalar(select(StoryRevision))
    state = (await client.get("canon/stories/" + pid)).json()
    assert state["project_only"] and state["revision_id"] is None and state["library_id"] is None
    assert state["references"] == [] and not state["lookup_job_id"]
    opening, = state["openings"]
    payload = dict(project_id=pid, chapter_id=chapter, request_id="try", opening_id=opening["id"])
    assert (await client.post("reading/runs", json={**payload, "opening_id": "z" * 26})).status_code == 422
    run = (await client.post("reading/runs", json=payload)).json()["run_id"]
    assert (await db.scalar(select(ReaderDraft))).text == "潮水初涨。"
    assert await reading_jobs.run_once()
    assert provider.writes and provider.checks
    for msg in [provider.writes[0]["messages"], provider.checks[0]]:
        assert "潮水初涨" in str(msg) and "在海边修船" in str(msg) and "隐秘暗号" not in str(msg)
    view = (await client.get("reading/runs/" + run)).json()
    assert view["stamp"]["revision_id"] is None
    assert any(e["kind"] == "unverified" for e in view["events"])
    assert not (await db.get(Chapter, chapter)).plain_text
    assert not await db.scalar(select(StoryRevision))
    action = dict(kind="save", request_id="save", stamp=view["stamp"],
                  draft_version=0, visible_seq=view["last_seq"] - 1)
    assert (await client.post("reading/runs/" + run + "/actions", json=action)).status_code == 409
    action["confirm_unverified"] = True
    assert (await client.post("reading/runs/" + run + "/actions", json=action)).status_code == 200
    assert await db.scalar(select(Chapter.plain_text).filter_by(id=chapter)) == "潮水初涨。\n宁舟放下船桨。"
    assert await reading_jobs.run_once()
    url = "canon/assets/" + saved["asset_id"] + "?project_id=" + pid
    assert (await client.delete(url + "&expected_version=1", headers=auth(accounts[1]))).status_code == 404
    assert (await client.delete(url + "&expected_version=0")).status_code == 409
    assert (await client.delete(url + "&expected_version=2")).status_code == 200
    assert (await client.get("reading/runs/" + run)).status_code == 409
    assert (await client.get("reading/runs/" + run + "/draft")).status_code == 409
    assert not (await client.get("canon/stories/" + pid)).json()["openings"]
    assert (await apply()).status_code == 409
