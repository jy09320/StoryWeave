"""End-to-end tests against the real Docker API.

Run: python tests/e2e_test.py
Requires: backend running at http://localhost:8001
"""

from __future__ import annotations

import json
import sys
import time
from typing import Any

import httpx

BASE = "http://localhost:8001/api"
TIMEOUT = 300  # 5 min for LLM calls

# Test data
EMAIL = "3079966793@qq.com"
PASSWORD = "123456tpf"
PROJECT_ID = None  # Will be filled after login
CHAPTER_ID = None  # Will be filled after login


class E2ETestResult:
    def __init__(self, name: str):
        self.name = name
        self.passed = False
        self.error: str | None = None
        self.details: dict[str, Any] = {}
        self.duration_ms: int = 0

    def __repr__(self):
        status = "PASS" if self.passed else "FAIL"
        return f"[{status}] {self.name} ({self.duration_ms}ms){f' -- {self.error}' if self.error else ''}"


results: list[E2ETestResult] = []
token: str = ""


def api(method: str, path: str, **kwargs) -> httpx.Response:
    """Make an authenticated API call."""
    headers = {"Authorization": f"Bearer {token}"}
    kwargs.setdefault("headers", {}).update(headers)
    kwargs.setdefault("timeout", TIMEOUT)
    return getattr(httpx, method)(f"{BASE}{path}", **kwargs)


def run_test(name: str, fn):
    """Run a test function and capture result."""
    r = E2ETestResult(name)
    start = time.monotonic()
    try:
        fn(r)
        if r.error is None:
            r.passed = True
    except Exception as e:
        r.error = f"{type(e).__name__}: {e}"
    r.duration_ms = int((time.monotonic() - start) * 1000)
    results.append(r)
    print(f"  {r}")


# ============================================================
# 1. Auth
# ============================================================

def test_login(r: E2ETestResult):
    global token
    resp = httpx.post(f"{BASE}/auth/login", json={"email": EMAIL, "password": PASSWORD}, timeout=10)
    if resp.status_code != 200:
        r.error = f"Login failed: {resp.status_code} {resp.text[:200]}"
        return
    data = resp.json()
    token = data.get("access_token", "")
    if not token:
        r.error = "No access_token in response"
        return
    r.details["token_prefix"] = token[:20]


def test_get_me(r: E2ETestResult):
    resp = api("get", "/auth/me")
    if resp.status_code != 200:
        r.error = f"GET /auth/me failed: {resp.status_code}"
        return
    data = resp.json()
    r.details["email"] = data.get("email")
    if data.get("email") != EMAIL:
        r.error = f"Wrong email: {data.get('email')}"


# ============================================================
# 2. Projects
# ============================================================

def test_list_projects(r: E2ETestResult):
    global PROJECT_ID
    resp = api("get", "/projects/")
    if resp.status_code != 200:
        r.error = f"GET /projects/ failed: {resp.status_code}"
        return
    projects = resp.json()
    if not projects:
        r.error = "No projects found"
        return
    # Find 怀云 project
    for p in projects:
        if "怀云" in p.get("title", ""):
            PROJECT_ID = p["id"]
            break
    if not PROJECT_ID:
        PROJECT_ID = projects[0]["id"]
    r.details["project_id"] = PROJECT_ID
    r.details["title"] = next((p["title"] for p in projects if p["id"] == PROJECT_ID), "")
    r.details["total_projects"] = len(projects)


def test_get_project_detail(r: E2ETestResult):
    resp = api("get", f"/projects/{PROJECT_ID}")
    if resp.status_code != 200:
        r.error = f"GET /projects/{PROJECT_ID} failed: {resp.status_code}"
        return
    data = resp.json()
    r.details["title"] = data.get("title")
    r.details["chapters_count"] = len(data.get("chapters", []))
    r.details["characters_count"] = len(data.get("project_characters", []))
    r.details["has_world_setting"] = data.get("world_setting") is not None


# ============================================================
# 3. Chapters
# ============================================================

def test_list_chapters(r: E2ETestResult):
    global CHAPTER_ID
    resp = api("get", f"/chapters/by-project/{PROJECT_ID}")
    if resp.status_code != 200:
        r.error = f"GET chapters failed: {resp.status_code}"
        return
    chapters = resp.json()
    if not chapters:
        r.error = "No chapters found"
        return
    CHAPTER_ID = chapters[0]["id"]
    r.details["chapter_id"] = CHAPTER_ID
    r.details["title"] = chapters[0].get("title", "")
    r.details["total_chapters"] = len(chapters)


def test_get_chapter(r: E2ETestResult):
    resp = api("get", f"/chapters/{CHAPTER_ID}")
    if resp.status_code != 200:
        r.error = f"GET /chapters/{CHAPTER_ID} failed: {resp.status_code}"
        return
    data = resp.json()
    r.details["title"] = data.get("title")
    r.details["word_count"] = data.get("word_count")
    r.details["status"] = data.get("status")
    r.details["has_content"] = bool(data.get("content"))


def test_get_chapter_memory(r: E2ETestResult):
    resp = api("get", f"/chapters/{CHAPTER_ID}/memory")
    if resp.status_code == 200:
        data = resp.json()
        r.details["has_summary"] = bool(data.get("summary_short"))
        r.details["key_events_count"] = len(data.get("key_events", []))
        r.details["open_loops_count"] = len(data.get("open_loops", []))
    elif resp.status_code == 404:
        r.details["note"] = "No memory exists yet"
    else:
        r.error = f"GET memory failed: {resp.status_code}"


# ============================================================
# 4. AI Context & Retrieval Preview
# ============================================================

def test_context_preview(r: E2ETestResult):
    resp = api("post", "/ai/context-preview", json={
        "project_id": PROJECT_ID,
        "chapter_id": CHAPTER_ID,
        "text": "",
        "instruction": "继续写",
    })
    if resp.status_code != 200:
        r.error = f"context-preview failed: {resp.status_code} {resp.text[:200]}"
        return
    data = resp.json()
    r.details["intent"] = data.get("intent")
    r.details["sections_count"] = len(data.get("sections", []))
    r.details["has_final_instruction"] = bool(data.get("final_instruction"))
    meta = data.get("metadata", {})
    r.details["recent_memory_count"] = meta.get("recent_memory_count")
    r.details["has_story_memory"] = meta.get("has_story_memory")


def test_retrieval_preview(r: E2ETestResult):
    resp = api("post", "/ai/retrieval-preview", json={
        "project_id": PROJECT_ID,
        "chapter_id": CHAPTER_ID,
        "text": "云缨追查胭脂铺的线索",
        "instruction": "继续写",
    })
    if resp.status_code != 200:
        r.error = f"retrieval-preview failed: {resp.status_code} {resp.text[:200]}"
        return
    data = resp.json()
    r.details["query_terms_count"] = len(data.get("query_terms", []))
    r.details["chunks_count"] = len(data.get("chunks", []))
    meta = data.get("metadata", {})
    r.details["source"] = meta.get("source")


# ============================================================
# 5. AI Pipeline (Core Feature)
# ============================================================

def test_pipeline_generate(r: E2ETestResult):
    """Test fire-and-forget pipeline generation."""
    # Step 1: Submit job
    resp = api("post", "/ai/continuation/generate", json={
        "project_id": PROJECT_ID,
        "chapter_id": CHAPTER_ID,
        "text": "",
        "instruction": "续写50字",
    })
    if resp.status_code != 202:
        r.error = f"Expected 202, got {resp.status_code}: {resp.text[:200]}"
        return
    data = resp.json()
    request_id = data.get("request_id")
    if not request_id:
        r.error = "No request_id in response"
        return
    r.details["request_id"] = request_id

    # Step 2: Poll for result (up to 15 min, pipeline can be slow with deepseek-r1)
    for attempt in range(180):  # Max 15 minutes
        time.sleep(5)
        result_resp = api("get", f"/ai/continuation/result/{request_id}")
        if result_resp.status_code == 202:
            stage = result_resp.json().get("stage", "?")
            r.details["current_stage"] = stage
            continue
        if result_resp.status_code == 200:
            result = result_resp.json()
            content = result.get("final_content", "")
            r.details["content_length"] = len(content)

            cr = result.get("continuity_report", {})
            r.details["overall_score"] = cr.get("overall_score")
            r.details["severity"] = cr.get("severity")
            r.details["style_violations_count"] = len(cr.get("style_violations", []))
            r.details["ai_tell_issues_count"] = len(cr.get("ai_tell_issues", []))

            aigc = result.get("aigc_detection")
            if aigc:
                r.details["aigc_score"] = aigc.get("ai_score")
                r.details["aigc_verdict"] = aigc.get("verdict")

            r.details["revision_applied"] = result.get("revision_applied")
            ri = result.get("revision_info")
            if ri:
                r.details["revision_mode"] = ri.get("mode_used")
                r.details["revision_score_change"] = f"{ri.get('original_score')}->{ri.get('revised_score')}"

            trace_keys = [s.get("step_key") for s in result.get("trace", [])]
            r.details["trace_steps"] = trace_keys
            return
        r.error = f"Poll failed: {result_resp.status_code}"
        return

    r.error = "Timed out waiting for result (15 min)"


def test_pipeline_stream(r: E2ETestResult):
    """Test SSE streaming endpoint."""
    with httpx.stream("POST", f"{BASE}/ai/continuation/stream",
                       json={
                           "project_id": PROJECT_ID,
                           "chapter_id": CHAPTER_ID,
                           "text": "",
                           "instruction": "续写30字",
                       },
                       headers={"Authorization": f"Bearer {token}"},
                       timeout=300) as resp:
        if resp.status_code != 200:
            r.error = f"stream failed: {resp.status_code}"
            return

        event_count = 0
        has_complete = False
        has_content = False
        for line in resp.iter_lines():
            if line.startswith("event: "):
                event_type = line[7:].strip()
                event_count += 1
                if event_type == "complete":
                    has_complete = True
            if line.startswith("data: ") and '"chunk"' in line:
                has_content = True

        r.details["event_count"] = event_count
        r.details["has_complete_event"] = has_complete
        r.details["has_content_chunks"] = has_content

        if event_count == 0:
            r.error = "No SSE events received"


# ============================================================
# 6. Pipeline with Revision Modes
# ============================================================

def _poll_result(r: E2ETestResult, request_id: str, max_wait: int = 900) -> dict | None:
    """Poll for pipeline result (default 15 min)."""
    for _ in range(max_wait // 5):
        time.sleep(5)
        resp = api("get", f"/ai/continuation/result/{request_id}")
        if resp.status_code == 200:
            return resp.json()
        if resp.status_code != 202:
            r.error = f"Poll failed: {resp.status_code}"
            return None
    r.error = "Timed out"
    return None


def test_pipeline_anti_detect_mode(r: E2ETestResult):
    resp = api("post", "/ai/continuation/generate", json={
        "project_id": PROJECT_ID,
        "chapter_id": CHAPTER_ID,
        "text": "",
        "instruction": "续写30字",
        "revision_mode": "anti-detect",
    })
    if resp.status_code != 202:
        r.error = f"Expected 202, got {resp.status_code}"
        return
    result = _poll_result(r, resp.json().get("request_id"))
    if result and not r.error:
        r.details["revision_applied"] = result.get("revision_applied")
        ri = result.get("revision_info")
        if ri:
            r.details["mode_used"] = ri.get("mode_used")
        r.details["aigc_score"] = (result.get("aigc_detection") or {}).get("ai_score")


def test_pipeline_polish_mode(r: E2ETestResult):
    resp = api("post", "/ai/continuation/generate", json={
        "project_id": PROJECT_ID,
        "chapter_id": CHAPTER_ID,
        "text": "",
        "instruction": "续写30字",
        "revision_mode": "polish",
    })
    if resp.status_code != 202:
        r.error = f"Expected 202, got {resp.status_code}"
        return
    result = _poll_result(r, resp.json().get("request_id"))
    if result and not r.error:
        ri = result.get("revision_info")
        if ri:
            r.details["mode_used"] = ri.get("mode_used")


# ============================================================
# 7. Story Graph
# ============================================================

def test_story_graph(r: E2ETestResult):
    resp = api("get", f"/projects/{PROJECT_ID}/story-graph")
    if resp.status_code != 200:
        r.error = f"story-graph failed: {resp.status_code}"
        return
    data = resp.json()
    r.details["entities_count"] = len(data.get("entities", []))
    r.details["events_count"] = len(data.get("events", []))
    r.details["relations_count"] = len(data.get("relations", []))
    r.details["open_loops_count"] = len(data.get("open_loops", []))

    # Check hook lifecycle
    loops = data.get("open_loops", [])
    statuses = set(l.get("status") for l in loops)
    r.details["loop_statuses"] = list(statuses)


# ============================================================
# 8. Characters
# ============================================================

def test_list_characters(r: E2ETestResult):
    resp = api("get", "/characters/")
    if resp.status_code != 200:
        r.error = f"GET /characters/ failed: {resp.status_code}"
        return
    chars = resp.json()
    r.details["total_characters"] = len(chars)
    if chars:
        r.details["first_character"] = chars[0].get("name", "")


# ============================================================
# 9. Runtime Settings
# ============================================================

def test_runtime_settings(r: E2ETestResult):
    resp = api("get", "/ai/runtime-settings")
    if resp.status_code == 200:
        data = resp.json()
        r.details["provider"] = data.get("provider")
        r.details["model_id"] = data.get("model_id")
    elif resp.status_code == 404:
        r.details["note"] = "No runtime settings configured"
    else:
        r.error = f"GET runtime-settings failed: {resp.status_code}"


def test_runtime_configs(r: E2ETestResult):
    resp = api("get", "/ai/runtime-settings/configs")
    if resp.status_code != 200:
        r.error = f"GET configs failed: {resp.status_code}"
        return
    data = resp.json()
    r.details["configs_count"] = len(data.get("configs", []))


# ============================================================
# 10. Health
# ============================================================

def test_health(r: E2ETestResult):
    resp = httpx.get(f"{BASE}/health", timeout=5)
    if resp.status_code != 200:
        r.error = f"health check failed: {resp.status_code}"
        return
    r.details["status"] = resp.json().get("status")


# ============================================================
# Run all tests
# ============================================================

def main():
    global PROJECT_ID, CHAPTER_ID

    print("=" * 60)
    print("偶记 E2E 测试 — 真实 Docker API")
    print("=" * 60)

    # Phase 1: Auth + Setup
    print("\n[1/6] 认证")
    run_test("登录", test_login)
    run_test("获取用户信息", test_get_me)

    if not token:
        print("\n登录失败，无法继续。")
        sys.exit(1)

    # Phase 2: Data Setup
    print("\n[2/6] 数据准备")
    run_test("获取项目列表", test_list_projects)
    run_test("获取项目详情", test_get_project_detail)
    run_test("获取章节列表", test_list_chapters)
    run_test("获取章节详情", test_get_chapter)
    run_test("获取章节记忆", test_get_chapter_memory)

    if not PROJECT_ID or not CHAPTER_ID:
        print("\n项目/章节数据缺失，无法继续。")
        sys.exit(1)

    # Phase 3: AI Preview (no LLM generation)
    print("\n[3/6] AI 预览（无生成）")
    run_test("上下文预览", test_context_preview)
    run_test("检索预览", test_retrieval_preview)

    # Phase 4: Pipeline Generation (with LLM)
    print("\n[4/6] AI 续写 Pipeline（含 LLM）")
    run_test("Pipeline 生成（含 AIGC + 自动修订）", test_pipeline_generate)
    run_test("Pipeline 流式生成", test_pipeline_stream)

    # Phase 5: Revision Modes
    print("\n[5/6] 修订模式")
    run_test("反检测修订模式", test_pipeline_anti_detect_mode)
    run_test("润色修订模式", test_pipeline_polish_mode)

    # Phase 6: Other Features
    print("\n[6/6] 其他功能")
    run_test("故事图谱（伏笔生命周期）", test_story_graph)
    run_test("角色列表", test_list_characters)
    run_test("运行时设置", test_runtime_settings)
    run_test("运行时配置列表", test_runtime_configs)
    run_test("健康检查", test_health)

    # Summary
    print("\n" + "=" * 60)
    passed = sum(1 for r in results if r.passed)
    failed = sum(1 for r in results if not r.passed)
    total_time = sum(r.duration_ms for r in results)
    print(f"结果: {passed} passed / {failed} failed / {len(results)} total ({total_time}ms)")
    print("=" * 60)

    if failed > 0:
        print("\n失败的测试:")
        for r in results:
            if not r.passed:
                print(f"  FAIL: {r.name}")
                print(f"    error: {r.error}")
                if r.details:
                    print(f"    details: {json.dumps(r.details, ensure_ascii=False)}")

    # Print details for passed tests
    print("\n详细结果:")
    for r in results:
        if r.passed and r.details:
            print(f"  {r.name}: {json.dumps(r.details, ensure_ascii=False)}")

    sys.exit(1 if failed > 0 else 0)


if __name__ == "__main__":
    main()
