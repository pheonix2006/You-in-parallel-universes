"""
E2E 全流程测试 — 模拟用户完整操作链路 (You in Parallel Universes)

用法:
    uv run python tests/e2e/e2e_test.py

前置条件:
    - 后端已在运行: uv run python backend/run.py
    - .env 已配置有效 API Key

测试流程:
    1. Health check
    2. 调用 /api/generate (SSE) → 验证主题 + 脚本 + 漫画生成
    3. 调用 /api/history → 验证历史记录
    4. 并发 /api/generate SSE 请求不崩溃
    5. 漫画生成验证错误测试
"""
from __future__ import annotations

import json
import sys
import time

import httpx

API_BASE = "http://localhost:8889"
TIMEOUT_SCRIPT = 180  # LLM script generation may be slow
TIMEOUT_COMIC = 300   # Image gen can be very slow

passed = 0
failed = 0


def log_step(name: str):
    print(f"\n{'─' * 60}")
    print(f"  STEP: {name}")
    print(f"{'─' * 60}")


def log_pass(msg: str):
    global passed
    passed += 1
    print(f"  [PASS] {msg}")


def log_fail(msg: str):
    global failed
    failed += 1
    print(f"  [FAIL] {msg}")


def parse_sse_stream(resp_lines):
    """Parse SSE lines into a list of (event_type, data_dict) tuples."""
    events = []
    current_event = ""
    for line in resp_lines:
        if line.startswith("event: "):
            current_event = line[7:]
        elif line.startswith("data: ") and current_event:
            try:
                data = json.loads(line[6:])
            except json.JSONDecodeError:
                data = {}
            events.append((current_event, data))
            current_event = ""
    return events


def test_health(client: httpx.Client):
    log_step("1. Health Check")
    resp = client.get("/health")
    assert resp.status_code == 200, f"status={resp.status_code}"
    body = resp.json()
    assert body["status"] == "ok"
    assert body["app"] == "You in Parallel Universes"
    log_pass(f"Backend is healthy: {body}")


def test_generate_pipeline(client: httpx.Client) -> dict:
    """Unified pipeline: SSE stream from /api/generate."""
    log_step("2. Generate Pipeline (Script + Comic via SSE)")
    t0 = time.time()

    with client.stream(
        "POST", "/api/generate",
        json={"captured_image": ""},
        timeout=TIMEOUT_COMIC,
    ) as resp:
        assert resp.status_code == 200, f"status={resp.status_code}"

        script_data = {}
        comic_data = {}
        theme_data = {}

        for line in resp.iter_lines():
            if line.startswith("event: "):
                current_event = line[7:]
            elif line.startswith("data: ") and current_event:
                try:
                    data = json.loads(line[6:])
                except json.JSONDecodeError:
                    data = {}

                if current_event == "theme":
                    theme_data = data
                    print(f"  Theme: {data.get('theme_name_zh', '?')}")
                elif current_event == "thinking":
                    # thinking chunks are verbose, just note it
                    pass
                elif current_event == "script":
                    script_data = data
                    slang = data.get("slang", "?")
                    panel_count = data.get("panel_count", 0)
                    print(f"  Script received: slang='{slang}', panels={panel_count}")
                elif current_event == "comic":
                    comic_data = data
                    print(f"  Comic URL: {data.get('comic_url', '?')}")
                elif current_event == "error":
                    log_fail(f"SSE error: {data.get('message', '?')} (code={data.get('code', '?')})")
                    return {"code": -1}
                elif current_event == "done":
                    print("  SSE stream completed (done event)")
                current_event = ""

    elapsed = time.time() - t0
    print(f"  Total pipeline time: {elapsed:.1f}s")

    # --- Validate theme ---
    if theme_data:
        for field in ("theme_id", "theme_name_zh"):
            if theme_data.get(field):
                log_pass(f"Theme field '{field}' present: {theme_data[field]}")
            else:
                log_fail(f"Missing theme field: {field}")
    else:
        log_fail("No theme event received")

    # --- Validate script data ---
    if script_data:
        for field in ("slang", "origin", "explanation", "panel_count", "panels"):
            if not script_data.get(field):
                log_fail(f"Missing script field: {field}")

        panel_count = script_data.get("panel_count", 0)
        panels = script_data.get("panels", [])

        if isinstance(panel_count, int) and 3 <= panel_count <= 6:
            log_pass(f"panel_count valid: {panel_count}")
        else:
            log_fail(f"panel_count out of range [3,6]: {panel_count}")

        if len(panels) == panel_count:
            log_pass(f"panels count matches panel_count: {len(panels)}")
        else:
            log_fail(f"panels count ({len(panels)}) != panel_count ({panel_count})")

        for i, panel in enumerate(panels):
            scene = panel.get("scene", "")
            dialogue = panel.get("dialogue", "")
            print(f"  Panel {i + 1}: scene={scene[:50]}... dialogue={dialogue[:40]}...")
            if scene:
                log_pass(f"Panel {i + 1}: scene OK ({len(scene)} chars)")
            else:
                log_fail(f"Panel {i + 1} missing scene")
    else:
        log_fail("No script event received")

    # --- Validate comic data ---
    if comic_data:
        for field in ("comic_url", "thumbnail_url", "history_id"):
            if not comic_data.get(field):
                log_fail(f"Missing comic field: {field}")

        comic_url = comic_data.get("comic_url", "")
        if comic_url:
            comic_resp = client.get(comic_url)
            if comic_resp.status_code == 200 and len(comic_resp.content) > 1000:
                log_pass(f"Comic image accessible ({len(comic_resp.content)} bytes)")
            else:
                log_fail(f"Comic image not accessible: status={comic_resp.status_code}")
    else:
        log_fail("No comic event received")

    log_pass(f"Full pipeline completed in {elapsed:.1f}s")
    return {"code": 0, "data": {**script_data, **comic_data}}


def test_history(client: httpx.Client):
    log_step("3. History Records")

    resp = client.get("/api/history", params={"page": 1, "page_size": 10}, timeout=10)
    body = resp.json()

    print(f"  Code: {body.get('code')}")
    data = body.get("data", {})
    items = data.get("items", [])
    total = data.get("total", 0)

    print(f"  Total records: {total}")
    print(f"  Page items: {len(items)}")

    if total > 0:
        latest = items[0]
        print(f"  Latest: {latest.get('slang', '?')} @ {latest.get('created_at', '?')}")
        log_pass(f"History has {total} records")

        for field in ("id", "slang", "origin", "explanation", "panel_count",
                       "comic_url", "thumbnail_url", "comic_prompt", "created_at"):
            if not latest.get(field):
                log_fail(f"Latest history item missing field: {field}")
    else:
        log_fail("No history records found")


def test_concurrent_generate_requests(client: httpx.Client):
    """并发 SSE 生成请求不崩溃。"""
    log_step("4. Concurrent Generate Requests (SSE)")
    import concurrent.futures

    def make_request():
        try:
            with client.stream(
                "POST", "/api/generate",
                json={"captured_image": ""},
                timeout=TIMEOUT_COMIC,
            ) as resp:
                # Consume the full SSE stream
                for line in resp.iter_lines():
                    pass
                return resp.status_code
        except Exception:
            return None

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        futures = [executor.submit(make_request) for _ in range(3)]
        results = [f.result() for f in futures]

    valid = [r for r in results if r is not None]
    if len(valid) == 3:
        log_pass(f"All {len(valid)} concurrent SSE requests completed with status codes: {valid}")
    else:
        log_fail(f"Some concurrent SSE requests failed: {results}")


def test_history_pagination_edge_cases(client: httpx.Client):
    """历史记录分页边界。"""
    log_step("5. History Pagination Edge Cases")

    resp = client.get("/api/history", params={"page": 0, "page_size": 10})
    if resp.status_code == 422:
        log_pass("page=0 correctly rejected (422)")
    else:
        log_fail(f"page=0 should be rejected, got {resp.status_code}")

    resp = client.get("/api/history", params={"page": 1, "page_size": 200})
    if resp.status_code == 422:
        log_pass("page_size=200 correctly rejected (422)")
    else:
        log_fail(f"page_size=200 should be rejected, got {resp.status_code}")

    resp = client.get("/api/history", params={"page": -1, "page_size": 10})
    if resp.status_code == 422:
        log_pass("page=-1 correctly rejected (422)")
    else:
        log_fail(f"page=-1 should be rejected, got {resp.status_code}")


def test_generate_comic_validation_errors(client: httpx.Client):
    """漫画生成请求验证错误 (/api/generate-comic 仍然可用)。"""
    log_step("6. Comic Generation Validation Errors")

    # Missing required fields
    resp = client.post(
        "/api/generate-comic",
        json={"slang": "test"},
        timeout=10,
    )
    if resp.status_code == 422:
        log_pass("Missing required fields correctly rejected (422)")
    else:
        log_fail(f"Missing fields should be rejected, got {resp.status_code}")

    # Empty request body
    resp = client.post(
        "/api/generate-comic",
        json={},
        timeout=10,
    )
    if resp.status_code == 422:
        log_pass("Empty request body correctly rejected (422)")
    else:
        log_fail(f"Empty body should be rejected, got {resp.status_code}")

    # panel_count out of range
    resp = client.post(
        "/api/generate-comic",
        json={
            "slang": "test",
            "origin": "test",
            "explanation": "test",
            "panel_count": 2,
            "panels": [{"scene": "test", "dialogue": ""}],
        },
        timeout=10,
    )
    if resp.status_code == 422:
        log_pass("panel_count=2 correctly rejected (422)")
    else:
        log_fail(f"panel_count=2 should be rejected, got {resp.status_code}")


def test_health_app_name(client: httpx.Client):
    """验证 health 端点返回正确的应用名称。"""
    log_step("7. Health App Name Validation")
    resp = client.get("/health")
    body = resp.json()
    app_name = body.get("app", "")
    if app_name == "You in Parallel Universes":
        log_pass(f"App name correct: {app_name}")
    else:
        log_fail(f"App name incorrect: expected 'You in Parallel Universes', got '{app_name}'")


def main():
    print("=" * 60)
    print("  You in Parallel Universes E2E Full Flow Test")
    print("  Simulates: SSE Pipeline (Script + Comic) → History")
    print("=" * 60)

    # Check backend is reachable
    try:
        with httpx.Client(base_url=API_BASE, timeout=5) as client:
            client.get("/health")
    except Exception as e:
        print(f"\n[FATAL] Cannot reach backend at {API_BASE}")
        print(f"  Error: {e}")
        print(f"\n  Start backend first:")
        print(f"    uv run python backend/run.py")
        sys.exit(1)

    # Run tests
    timeout = httpx.Timeout(connect=10.0, read=TIMEOUT_COMIC, write=30.0, pool=10.0)
    with httpx.Client(base_url=API_BASE, timeout=timeout) as client:
        try:
            test_health(client)
            test_health_app_name(client)

            result = test_generate_pipeline(client)
            if result.get("code") != 0:
                print("\n[FATAL] SSE pipeline failed, skipping dependent tests")
                print_results()
                sys.exit(1)

            test_history(client)
            test_concurrent_generate_requests(client)
            test_history_pagination_edge_cases(client)
            test_generate_comic_validation_errors(client)

        except httpx.TimeoutException as e:
            log_fail(f"Request timed out: {e}")
        except Exception as e:
            log_fail(f"Unexpected error: {e}")
            import traceback
            traceback.print_exc()

    print_results()


def print_results():
    print("\n" + "=" * 60)
    total = passed + failed
    if failed == 0:
        print(f"  ALL TESTS PASSED ({passed}/{total})")
    else:
        print(f"  RESULTS: {passed} passed, {failed} failed ({total} total)")
    print("=" * 60)

    if failed > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
