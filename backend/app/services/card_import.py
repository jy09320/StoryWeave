"""Read-only, independently implemented CCv2, CCv3 and World Info adapter."""
import base64
import hashlib
import json
import math
import re
import zlib
from typing import NoReturn

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User
from app.models.canon import CanonEntity, ProjectRule
from app.models.reading import ProjectAsset, ProjectAssetEntry
from app.schemas.canon import (
    ApplyAsset, AssetItem, AssetPreview, AssetReceipt, AssetSelection, AssetVisibility, ParsedAsset, StoryStart,
)
from app.services.canon_ingest import _binding
from app.services.canon_refresh import source_epoch

MAX_JSON = 1024 * 1024
MAX_UPLOAD = 8 * MAX_JSON
PNG = b"\x89PNG\r\n\x1a\n"
VERSIONS = {"chara_card_v2": "2.0", "chara_card_v3": "3.0"}
DESTINATIONS = {"profile": "本篇人物资料", "opening": "可选开篇草稿", "world": "本篇条件资料"}
CONDITIONS = ("and_any", "not_all", "not_any", "and_all")


def _invalid(path: str, reason: str) -> NoReturn:
    raise HTTPException(422, f"{path} · {reason}")


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        _invalid("JSON", "字段重复")
    return result


def _validate_tree(value, depth=0):
    if depth > 24:
        _invalid("JSON", "嵌套超过 24 层")
    if isinstance(value, dict):
        if len(value) > 256:
            _invalid("entries" if depth else "JSON", "对象字段过多")
        for key, child in value.items():
            _validate_tree(key, depth + 1)
            _validate_tree(child, depth + 1)
    elif isinstance(value, list):
        if len(value) > 1024:
            _invalid("entries", "列表过长")
        for child in value:
            _validate_tree(child, depth + 1)
    elif isinstance(value, str):
        if "\0" in value:
            _invalid("JSON", "不支持空字符")
        value.encode("utf-8")
    elif isinstance(value, float) and not math.isfinite(value):
        _invalid("JSON", "无效数字")


def _typed(value, expected, path):
    if type(value) is not expected:
        _invalid(path, "缺少字段或类型不正确")
    return value


def _document(raw: bytes) -> dict:
    if len(raw) > MAX_JSON:
        raise HTTPException(413, "JSON 不能超过 1 MiB")
    try:
        value = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique)
        _validate_tree(value)
    except (ValueError, RecursionError):
        _invalid("JSON", "需要有效的 UTF-8 JSON 文件")
    return _typed(value, dict, "JSON")


def _ignored(asset, obj, prefix, known):
    for field in sorted(obj.keys() - known):
        label = field if re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]{0,63}", field) else "未知字段"
        if len(asset.ignored) >= 512:
            if len(asset.ignored) == 512:
                asset.ignored.append("其余未支持字段已忽略")
            break
        asset.ignored.append(f"{prefix}{label} · 不支持，已忽略")


def _clean(asset, path, text):
    _typed(text, str, path)
    if "@@" in text:
        lines = text.splitlines(keepends=True)
        text = "".join(line for line in lines if not line.lstrip().startswith("@@"))
        asset.ignored.append(f"{path} · 忽略装饰器行")
    if "{{" in text or "}}" in text:
        asset.ignored.append(f"{path} · 已移除宏")
        text = re.sub(r"\{\{[^{}]*\}\}", "", text)
        if "{{" in text or "}}" in text:
            return ""
    return text.strip()


def _name(asset, value, path):
    name = _clean(asset, path, value)
    if not 1 <= len(name) <= 100:
        _invalid(path, "名称须为 1 至 100 字")
    return name


def _item(asset, path, kind, raw, reason=None, **conditions):
    text = _clean(asset, path, raw)
    if not text and kind != "world" and not raw.strip():
        return
    if not text:
        reason = reason or "没有可用文本"
    kept = text[:8000]
    asset.items.append(AssetItem(
        path=path, kind=kind, destination=DESTINATIONS[kind], text=kept,
        original_length=len(raw), kept_length=len(kept), needs_consent=len(text) > len(kept),
        enabled=not reason, reason=reason, **conditions,
    ))


def _keys(entry, path, plural, singular):
    if plural in entry and singular in entry:
        _invalid(f"{path}.{plural}", "重复提供关键词字段")
    name = singular if singular in entry else plural
    values = _typed(entry.get(name, []), list, f"{path}.{name}")
    if len(values) > 64:
        _invalid(f"{path}.{name}", "关键词不能超过 64 个")
    keys = []
    for index, key in enumerate(values):
        key = _typed(key, str, f"{path}.{name}[{index}]").strip()
        if not key or len(key) > 128:
            _invalid(f"{path}.{name}[{index}]", "关键词须为 1 至 128 字")
        keys.append(key)
    return keys


ENTRY_FIELDS = {"keys", "key", "secondary_keys", "keysecondary", "content", "selectiveLogic",
                "enabled", "disable", "constant", "use_regex", "selective"}
METADATA = {"id", "uid", "comment", "name", "order", "insertion_order", "position", "displayIndex",
            "priority", "depth", "role", "addMemo", "automationId", "groupWeight", "useProbability",
            "excludeRecursion", "preventRecursion"}
NEUTRAL = {"extensions": {}, "probability": 100, "vectorized": False, "group": "", "groupOverride": False,
           "caseSensitive": False, "matchWholeWords": False, "useGroupScoring": False, "scanDepth": None,
           "delayUntilRecursion": False, "sticky": 0, "cooldown": 0, "delay": 0, "triggers": [],
           "matchPersonaDescription": False, "matchCharacterDescription": False, "matchCharacterPersonality": False,
           "matchCharacterDepthPrompt": False, "matchScenario": False, "matchCreatorNotes": False}


def _unsupported(entry):
    for key in entry.keys() - ENTRY_FIELDS - METADATA:
        if key not in NEUTRAL or entry[key] not in (None, NEUTRAL[key]):
            return True
    return False


def _entry(asset, path, entry):
    _typed(entry, dict, path)
    _ignored(asset, entry, path + ".", ENTRY_FIELDS)
    keys = _keys(entry, path, "keys", "key")
    secondary = _keys(entry, path, "secondary_keys", "keysecondary")

    def flag(name, default=False):
        return _typed(entry.get(name, default), bool, f"{path}.{name}")

    enabled, disabled = flag("enabled", True), flag("disable")
    constant, regex = flag("constant"), flag("use_regex")
    selective = flag("selective", bool(secondary))
    logic = entry.get("selectiveLogic", 0)
    reason = None
    if not enabled or disabled:
        reason = "原条目已停用"
    if regex or any(k.startswith("/") and "/" in k[1:] for k in keys + secondary):
        reason = "不支持正则关键词"
        keys, secondary = [], []
    elif any("{{" in k or "}}" in k or "@@" in k for k in keys + secondary):
        reason = "不支持宏或装饰器关键词"
        keys, secondary = [], []
    elif _unsupported(entry):
        reason = "存在不支持的扩展条件"
    elif type(logic) is not int or logic not in range(len(CONDITIONS)):
        reason = "不支持的匹配逻辑"
    elif not constant and not keys:
        reason = "缺少主关键词"
    elif secondary and not selective:
        reason = "次关键词与匹配开关冲突"
    if reason:
        asset.ignored.append(f"{path} · {reason}")
    condition = CONDITIONS[logic] if secondary and not reason else "none"
    content = _typed(entry.get("content"), str, f"{path}.content")
    _item(asset, path, "world", content, reason, keys=keys, secondary_keys=secondary,
          condition=condition, constant=constant)


def _book(asset, book, prefix=""):
    _typed(book, dict, prefix.rstrip("."))
    _ignored(asset, book, prefix, {"entries", "name"})
    if "name" in book:
        label = _name(asset, book["name"], prefix + "name")
        if not prefix:
            asset.name = label
    entries = book.get("entries")
    path = prefix + "entries"
    if not isinstance(entries, (list, dict)) or not 1 <= len(entries) <= 200:
        _invalid(path, "需要含 1 至 200 项的数组或 ID 索引对象")
    if isinstance(entries, dict) and not all(re.fullmatch(r"[0-9]{1,16}", key) for key in entries):
        _invalid(path, "条目 ID 必须为数字")
    for key, entry in (entries.items() if isinstance(entries, dict) else enumerate(entries)):
        _entry(asset, f"{path}[{key}]", entry)


def _parse_json(raw, source="json"):
    obj = _document(raw)
    if source == "json" and "entries" in obj and not obj.keys() & {"spec", "spec_version", "data"}:
        asset = ParsedAsset(spec="world_info", name="独立世界书")
        _book(asset, obj)
        return asset
    spec = _typed(obj.get("spec"), str, "spec")
    required = {"chara": "chara_card_v2", "ccv3": "chara_card_v3"}.get(source)
    if spec not in VERSIONS or required and spec != required:
        _invalid("spec", "仅支持对应的 V2 或 V3 角色卡")
    if obj.get("spec_version") != VERSIONS[spec]:
        _invalid("spec_version", "版本与格式不符")
    data = _typed(obj.get("data"), dict, "data")
    asset = ParsedAsset(spec=spec, name="", source=source)
    asset.name = _name(asset, data.get("name"), "data.name")
    _ignored(asset, obj, "", {"spec", "spec_version", "data"})
    _ignored(asset, data, "data.", {"name", "description", "personality", "first_mes",
                                    "alternate_greetings", "character_book"})
    for field in ("description", "personality", "first_mes"):
        if field in data:
            _item(asset, "data." + field, "opening" if field == "first_mes" else "profile", data[field])
    greetings = _typed(data.get("alternate_greetings", []), list, "data.alternate_greetings")
    if len(greetings) > 32:
        _invalid("data.alternate_greetings", "最多支持 32 个备选开篇")
    for i, greeting in enumerate(greetings):
        _item(asset, f"data.alternate_greetings[{i}]", "opening", greeting)
    if "character_book" in data:
        _book(asset, data["character_book"], "data.character_book.")
    return asset


def _png_blocks(raw):
    """Walk bounded chunks without decoding images, compressed text or remote assets."""
    pos = len(PNG)
    blocks = {}
    pixels = False
    for index in range(4096):
        if pos + 12 > len(raw):
            _invalid("PNG", "文件不完整")
        size = int.from_bytes(raw[pos:pos + 4], "big")
        end = pos + 8 + size
        if end + 4 > len(raw):
            _invalid("PNG", "块长度错误")
        tag = raw[pos + 4:pos + 8]
        body = raw[pos + 8:end]
        valid = zlib.crc32(raw[pos + 4:end]) == int.from_bytes(raw[end:end + 4], "big")
        pos = end + 4
        if (index == 0) != (tag == b"IHDR") or (tag == b"IHDR" and size != 13):
            _invalid("PNG", "文件头错误")
        if tag == b"tEXt":
            name, sep, payload = body.partition(b"\0")
            if name in (b"ccv3", b"chara"):
                if name in blocks:
                    _invalid("PNG", "角色卡块重复")
                blocks[name] = payload if sep and valid else None
                continue
        if not valid:
            _invalid("PNG", "校验失败")
        if tag == b"IDAT":
            pixels = True
        if tag == b"IEND":
            if size or not pixels or pos != len(raw):
                _invalid("PNG", "文件结构错误")
            return blocks
    _invalid("PNG", "块数量过多")


def _decode(payload, source):
    if not payload:
        _invalid(source, "块损坏或为空")
    if len(payload) > 4 * ((MAX_JSON + 2) // 3):
        raise HTTPException(413, "角色卡 JSON 不能超过 1 MiB")
    try:
        raw = base64.b64decode(payload, validate=True)
    except ValueError:
        _invalid(source, "无效 Base64")
    return _parse_json(raw, source)


def parse_asset(raw: bytes) -> ParsedAsset:
    if len(raw) > MAX_UPLOAD:
        raise HTTPException(413, "文件不能超过 8 MiB")
    if not raw.startswith(PNG):
        return _parse_json(raw)
    blocks = _png_blocks(raw)
    reason = "缺少 ccv3 块"
    if b"ccv3" in blocks:
        try:
            return _decode(blocks[b"ccv3"], "ccv3")
        except HTTPException as exc:
            if b"chara" not in blocks:
                raise
            reason = f"ccv3 校验失败（{exc.detail}）"
    if b"chara" not in blocks:
        _invalid("PNG", "未找到 ccv3 或 chara 角色卡")
    asset = _decode(blocks[b"chara"], "chara")
    asset.fallback_reason = reason + "，已改用 chara"
    return asset


def validate_selection(preview: AssetPreview, selection: AssetSelection):
    if selection.digest != preview.digest:
        raise HTTPException(409, "文件或本篇版本已变化，请重新预览")
    paths = set(selection.paths)
    chosen = [item for item in preview.items if item.enabled and item.path in paths]
    if len(chosen) != len(selection.paths) or len(paths) != len(selection.paths):
        _invalid("paths", "只能选择可用条目且不能重复")
    if sum(item.kind == "opening" for item in chosen) > 1:
        _invalid("paths", "只能选择一个开篇")
    if any(item.needs_consent for item in chosen) and not selection.accept_truncation:
        _invalid("accept_truncation", "请确认所选条目的裁剪")
    return chosen


async def preview_asset(db: AsyncSession, owner_id: str, project_id: str | None, raw: bytes,
                        selection: AssetSelection | None, *, lock=False) -> AssetPreview:
    binding = await _binding(db, owner_id, project_id, lock=lock) if project_id else None
    asset = parse_asset(raw)
    epoch = await source_epoch(db, owner_id, project_id, lock=lock) if binding else 0
    locked = await db.execute(
        select(ProjectRule.subject_id, CanonEntity.name)
        .outerjoin(CanonEntity, CanonEntity.id == ProjectRule.subject_id)
        .where(ProjectRule.project_id == project_id, ProjectRule.locked)
    )
    names = {name or subject for subject, name in locked}
    if binding and binding.asset_epoch:
        names.update(await db.scalars(
            select(ProjectAsset.name).join(ProjectAssetEntry)
            .where(ProjectAsset.owner_id == owner_id, ProjectAsset.project_id == project_id,
                   ProjectAsset.revision_id == binding.revision_id, ~ProjectAsset.removed,
                   ProjectAssetEntry.visibility["locked"].as_boolean(),
                   ProjectAssetEntry.item["kind"].as_string() == "profile")
        ))
    seen = set()
    for item in asset.items:
        if asset.name in names or names.intersection(item.keys):
            item.conflicts.append("本篇已有同名锁定设定，不能覆盖")
        if item.text and (item.kind, item.text) in seen:
            item.conflicts.append("文件中有相同内容，请核对")
        seen.add((item.kind, item.text))

    preview = AssetPreview(**asset.model_dump(), project_id=project_id,
                           revision_id=binding.revision_id if binding else None,
                           state_version=binding.state_version if binding else 0, source_epoch=epoch, digest="")
    digest = hashlib.sha256(raw)
    digest.update(owner_id.encode())
    digest.update(preview.model_dump_json().encode())
    preview.digest = digest.hexdigest()
    if selection:
        validate_selection(preview, selection)
    return preview


def _receipt(asset):
    return AssetReceipt(asset_id=asset.id, project_id=asset.project_id, chapter_id=asset.chapter_id,
                        project_only=asset.revision_id is None, state_version=asset.state_version)


async def claim_import(db, owner, project_id, raw, data: ApplyAsset):
    # Serialize account-local request IDs in the same order as story creation.
    await db.execute(select(User.id).where(User.id == owner).with_for_update())
    fields = data.model_dump()
    if data.story and data.story.mode == "serial":
        fields["story"].pop("mode")  # Match pre-mode import receipts.
    fingerprint = hashlib.sha256(json.dumps(
        [project_id, hashlib.sha256(raw).hexdigest(), fields], sort_keys=True
    ).encode()).hexdigest()
    previous = await db.scalar(select(ProjectAsset).filter_by(owner_id=owner, request_id=data.request_id))
    if not previous:
        return fingerprint, None
    await _binding(db, owner, previous.project_id, lock=True)
    await db.refresh(previous)
    if previous.removed or previous.fingerprint != fingerprint:
        raise HTTPException(409, "本次导入已撤销或内容已变化")
    return fingerprint, _receipt(previous)


def _advance(binding):
    binding.state_version += 1
    binding.asset_epoch += 1
    return binding.state_version


async def save_asset(db, owner, preview: AssetPreview, data: ApplyAsset, fingerprint, new: StoryStart | None):
    project_id = new.project_id if new else preview.project_id
    binding = await _binding(db, owner, project_id)
    if binding.state_version != data.expected_version or binding.revision_id != preview.revision_id:
        raise HTTPException(409, "作品已变化，请重新预览")
    if data.visibility.keys() - set(data.paths):
        _invalid("visibility", "仅能设置所选条目的范围")
    chosen = validate_selection(preview, data)
    if new:
        locked = set(await db.scalars(select(ProjectRule.subject_id).filter_by(project_id=project_id, locked=True)))
        for item in chosen:
            if preview.name in locked or locked.intersection(item.keys):
                item.conflicts.append("新故事的愿望已锁定同名人物")
    if any(item.conflicts for item in chosen) and not data.acknowledge_conflicts:
        _invalid("conflicts", "请核对同名人物或重复条目，保留已有设定后重试")
    asset = ProjectAsset(project_id=project_id, owner_id=owner, request_id=data.request_id,
                         fingerprint=fingerprint, revision_id=binding.revision_id,
                         state_version=_advance(binding), chapter_id=new.chapter_id if new else None,
                         name=preview.name, spec=preview.spec, source=preview.source)
    db.add(asset)
    await db.flush()
    for index, item in enumerate(chosen):
        scope = data.visibility.get(item.path, AssetVisibility())
        if ((scope.audience == "named") != bool(scope.knowers)
                or any(not name.strip() or len(name) > 100 or "\x00" in name for name in scope.knowers)
                or (binding.project_only and scope.canon_from)
                or (item.kind == "opening" and (scope.from_chapter != 1 or scope.audience == "named"))):
            _invalid(item.path, "请核对知情人或原作进度")
        if scope.locked and (item.conflicts or item.kind == "opening" or scope.audience == "manual"):
            _invalid(item.path, "冲突、开篇和仅供查阅的条目不能锁定")
        db.add(ProjectAssetEntry(asset_id=asset.id, position=index, path=item.path,
                                 item=item.model_dump(), visibility=scope.model_dump()))
    await db.flush()
    return _receipt(asset)


async def list_assets(db, owner, project_id):
    binding = await _binding(db, owner, project_id, lock=False)
    rows = await db.execute(
        select(ProjectAsset, ProjectAssetEntry).join(ProjectAssetEntry)
        .where(ProjectAsset.owner_id == owner, ProjectAsset.project_id == project_id, ~ProjectAsset.removed)
        .order_by(ProjectAsset.state_version, ProjectAssetEntry.position)
    )
    result = {}
    for asset, entry in rows:
        view = result.setdefault(asset.id, dict(id=asset.id, name=asset.name, spec=asset.spec,
                                                current=asset.revision_id == binding.revision_id, entries=[]))
        view["entries"].append(dict(id=entry.id, item=entry.item, visibility=entry.visibility))
    return list(result.values())


async def remove_asset(db, owner, project_id, asset_id, expected_version):
    binding = await _binding(db, owner, project_id)
    asset = await db.scalar(select(ProjectAsset).filter_by(id=asset_id, project_id=project_id, owner_id=owner))
    if not asset or asset.removed:
        raise HTTPException(404, "本篇资料不存在")
    if binding.state_version != expected_version:
        raise HTTPException(409, "请重新核对作品版本")
    await db.execute(delete(ProjectAssetEntry).filter_by(asset_id=asset.id))
    asset.name = ""
    asset.removed = True
    return _advance(binding)
