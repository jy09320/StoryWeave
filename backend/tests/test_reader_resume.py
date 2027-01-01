import pytest

from tests.test_reader_actions import action, auth, candidate, client, post, provider, reader, stories


@pytest.mark.asyncio
async def test_resume_returns_owner_saved_position_not_unseen_tail(client, accounts, candidate):
    path, view = candidate
    resume = f"reading/projects/{view['project_id']}/resume"
    assert (await client.get(resume, headers=auth(accounts[1]))).status_code == 404
    response = await client.get(resume)
    assert response.status_code == 200
    assert "no-store" in response.headers["cache-control"]
    assert response.json() == dict(run_id=view["run_id"], chapter_id=view["chapter_id"],
                                   visible_seq=0, draft_version=0)
    draft = dict(text="手写🌙", visible_seq=2, draft_version=0)
    assert (await client.put(path + "/draft", json=draft)).status_code == 200
    assert (await client.get(resume)).json() == dict(run_id=view["run_id"], chapter_id=view["chapter_id"],
                                                    visible_seq=2, draft_version=1)
    result = await post(client, path, action(view, draft_version=1, visible_seq=2))
    assert (await client.get(resume)).json()["run_id"] == result["next_run_id"]
    await post(client, path, action(view, "undo", stamp=result["stamp"], draft_version=1, visible_seq=2))
    assert (await client.get(resume)).json()["run_id"] == view["run_id"]
