# LangGraph Test Strategy Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the backend LangGraph test suite trustworthy by aligning the `panel_count` contract, adding graph-level contract tests, and isolating real API smoke tests behind an explicit live gate.

**Architecture:** Keep normal development tests fully fake and deterministic. Use `tests/backend/unit` for fast module contracts, `tests/backend/integration` for compiled LangGraph and trace contracts with fake clients, and `tests/backend/live` for opt-in real API smoke tests. The canonical script/comic contract is `3 <= panel_count <= 6`.

**Tech Stack:** Python 3.12, pytest, pytest-asyncio, FastAPI ASGI tests, LangGraph `ainvoke` / `astream`, `uv`.

---

## File Map

- Modify: `pyproject.toml`
  - Add `live` pytest marker.
- Modify: `tests/backend/unit/test_comic_graph.py`
  - Replace invalid `panel_count=8` fixture with valid `panel_count=4`.
- Modify: `tests/backend/integration/test_trace_v2_integration.py`
  - Replace old `panel_count=8` fixtures with `panel_count=4`.
  - Add trace sanitize assertion for large image outputs.
- Create: `tests/backend/integration/test_script_graph_contract.py`
  - Graph-level fake LLM contract tests for `ScriptGraph`.
- Create: `tests/backend/integration/test_comic_graph_contract.py`
  - Graph-level fake image provider contract tests for `ComicGraph`.
- Create: `tests/backend/live/__init__.py`
  - Package marker for live tests.
- Create: `tests/backend/live/test_live_smoke.py`
  - Explicit `RUN_LIVE_API=1` live smoke tests.
- Delete: `tests/backend/integration/test_real_api.py`
  - Its role moves to `tests/backend/live/test_live_smoke.py`.
- Modify: `tests/e2e/e2e_test.py`
  - Replace `8-12` assertions/messages with `3-6`.
- Modify: `tests/README.md`
  - Document unit, fake integration, live, and manual E2E commands.
- Modify: `README.md`
  - Replace old `8-12 panel` wording with `3-6 panel` and document live gate.

---

### Task 1: Register Live Test Marker

**Files:**
- Modify: `pyproject.toml`

- [ ] **Step 1: Verify marker is currently missing**

Run:

```bash
uv run pytest --markers
```

Expected before this task: output does not include `@pytest.mark.live`.

- [ ] **Step 2: Add the marker**

In `pyproject.toml`, update `[tool.pytest.ini_options].markers` to:

```toml
markers = [
    "integration: marks tests as integration (deselect with '-m \"not integration\"')",
    "live: marks tests that call real external APIs and require RUN_LIVE_API=1",
]
```

- [ ] **Step 3: Verify marker is registered**

Run:

```bash
uv run pytest --markers
```

Expected: output includes:

```text
@pytest.mark.live: marks tests that call real external APIs and require RUN_LIVE_API=1
```

- [ ] **Step 4: Commit**

```bash
git add pyproject.toml
git commit -m "test: register live api pytest marker"
```

---

### Task 2: Align Existing Panel Fixtures To 3-6

**Files:**
- Modify: `tests/backend/unit/test_comic_graph.py`
- Modify: `tests/backend/integration/test_trace_v2_integration.py`
- Modify: `tests/e2e/e2e_test.py`

- [ ] **Step 1: Run the failing trace test**

Run:

```bash
uv run pytest tests/backend/integration/test_trace_v2_integration.py -q
```

Expected before this task:

```text
2 failed, 4 passed
```

The expected failures are:

```text
Graph execution failed: Invalid panel_count: 8, must be 3-6
assert 422 == 200
```

- [ ] **Step 2: Fix `tests/backend/unit/test_comic_graph.py` fixture**

Replace the invalid `8` panel input with a valid `4` panel input:

```python
inputs = {
    "slang": "Break a leg",
    "origin": "Western theater",
    "explanation": "Good luck",
    "panel_count": 4,
    "panels": [{"scene": f"Scene {i}", "dialogue": ""} for i in range(4)],
}
```

- [ ] **Step 3: Fix `tests/backend/integration/test_trace_v2_integration.py` script mock**

In `mock_llm_response`, replace the content payload with:

```python
content=json.dumps({
    "slang": "Break a leg",
    "origin": "Western theater tradition",
    "explanation": "Used to wish good luck",
    "panel_count": 4,
    "panels": [
        {"scene": "A nervous actor paces.", "dialogue": "Narrator: 'Opening night...'"},
        {"scene": "Friends give thumbs up.", "dialogue": "Friend: 'You've got this!'"},
        {"scene": "Actor steps onto stage.", "dialogue": ""},
        {"scene": "Standing ovation!", "dialogue": "Narrator: 'Break a leg indeed.'"},
    ],
})
```

- [ ] **Step 4: Fix `tests/backend/integration/test_trace_v2_integration.py` comic request fixtures**

For each `script_data` or mock response in the file, use:

```python
{
    "slang": "Test",
    "origin": "Test",
    "explanation": "Test",
    "panel_count": 4,
    "panels": [
        {"scene": f"Scene {i}", "dialogue": ""} for i in range(4)
    ],
}
```

For the trace-disabled mock response, use:

```python
content=json.dumps({
    "slang": "Test",
    "origin": "Test",
    "explanation": "Test",
    "panel_count": 4,
    "panels": [
        {"scene": f"s{i}", "dialogue": ""} for i in range(4)
    ],
})
```

- [ ] **Step 5: Fix `tests/e2e/e2e_test.py` panel assertions**

Replace:

```python
if not isinstance(panel_count, int) or not (8 <= panel_count <= 12):
    log_fail(f"panel_count out of range [8,12]: {panel_count}")
```

with:

```python
if not isinstance(panel_count, int) or not (3 <= panel_count <= 6):
    log_fail(f"panel_count out of range [3,6]: {panel_count}")
```

- [ ] **Step 6: Verify fixed tests**

Run:

```bash
uv run pytest tests/backend/unit/test_comic_graph.py tests/backend/integration/test_trace_v2_integration.py -q
```

Expected:

```text
passed
```

- [ ] **Step 7: Commit**

```bash
git add tests/backend/unit/test_comic_graph.py tests/backend/integration/test_trace_v2_integration.py tests/e2e/e2e_test.py
git commit -m "test: align panel count fixtures with current contract"
```

---

### Task 3: Add ScriptGraph Contract Tests

**Files:**
- Create: `tests/backend/integration/test_script_graph_contract.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/backend/integration/test_script_graph_contract.py`:

```python
"""Compiled ScriptGraph contract tests with fake LLM responses."""

import json
from unittest.mock import AsyncMock, patch

import pytest

from app.graphs.script_graph import build_script_graph
from app.services.llm_client import LLMResponse


def _make_config(settings):
    return {"configurable": {"settings": settings}}


def _script_payload(panel_count: int = 4) -> dict:
    return {
        "slang": "Break a leg",
        "origin": "Western theater tradition",
        "explanation": "Used to wish good luck before a performance.",
        "panel_count": panel_count,
        "panels": [
            {"scene": f"Scene {i + 1}", "dialogue": ""}
            for i in range(panel_count)
        ],
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("panel_count", [3, 4, 6])
async def test_script_graph_accepts_valid_panel_counts(tmp_data_dir, panel_count):
    from app.config import Settings

    settings = Settings()
    payload = _script_payload(panel_count)

    with patch("app.nodes.script_node.LLMClient") as MockClient:
        instance = MockClient.return_value
        instance.chat = AsyncMock(
            return_value=LLMResponse(content=json.dumps(payload), model="fake")
        )
        MockClient.extract_json_from_content = staticmethod(json.loads)

        result = await build_script_graph().ainvoke(
            {"trigger": "ok_gesture"},
            config=_make_config(settings),
        )

    assert result["slang"] == payload["slang"]
    assert result["panel_count"] == panel_count
    assert len(result["panels"]) == panel_count


@pytest.mark.asyncio
async def test_script_graph_rejects_invalid_panel_count(tmp_data_dir):
    from app.config import Settings

    settings = Settings()
    payload = _script_payload(2)

    with patch("app.nodes.script_node.LLMClient") as MockClient:
        instance = MockClient.return_value
        instance.chat = AsyncMock(
            return_value=LLMResponse(content=json.dumps(payload), model="fake")
        )
        MockClient.extract_json_from_content = staticmethod(json.loads)

        with pytest.raises(ValueError, match="Invalid panel_count"):
            await build_script_graph().ainvoke(
                {"trigger": "ok_gesture"},
                config=_make_config(settings),
            )


@pytest.mark.asyncio
async def test_script_graph_rejects_panel_count_mismatch(tmp_data_dir):
    from app.config import Settings

    settings = Settings()
    payload = _script_payload(4)
    payload["panels"] = payload["panels"][:3]

    with patch("app.nodes.script_node.LLMClient") as MockClient:
        instance = MockClient.return_value
        instance.chat = AsyncMock(
            return_value=LLMResponse(content=json.dumps(payload), model="fake")
        )
        MockClient.extract_json_from_content = staticmethod(json.loads)

        with pytest.raises(ValueError, match="panels length"):
            await build_script_graph().ainvoke(
                {"trigger": "ok_gesture"},
                config=_make_config(settings),
            )
```

- [ ] **Step 2: Run tests to verify RED**

Run:

```bash
uv run pytest tests/backend/integration/test_script_graph_contract.py -q
```

Expected before the file exists or before behavior is wired: fail due to missing file or failing contract. If the tests pass immediately because existing behavior already satisfies the contract, record that this is a characterization test for existing behavior and continue.

- [ ] **Step 3: Keep production code unchanged unless RED shows a real bug**

If these tests fail because of a real behavior mismatch, make the smallest production change needed in:

```text
backend/app/nodes/script_node.py
backend/app/services/script_service.py
backend/app/graphs/script_graph.py
```

Do not change the tests to match broken behavior.

- [ ] **Step 4: Verify GREEN**

Run:

```bash
uv run pytest tests/backend/integration/test_script_graph_contract.py -q
```

Expected:

```text
3 passed
```

- [ ] **Step 5: Commit**

```bash
git add tests/backend/integration/test_script_graph_contract.py backend/app/nodes/script_node.py backend/app/services/script_service.py backend/app/graphs/script_graph.py
git commit -m "test: add script graph contract coverage"
```

If no production files changed, only add the test file:

```bash
git add tests/backend/integration/test_script_graph_contract.py
git commit -m "test: add script graph contract coverage"
```

---

### Task 4: Add ComicGraph Happy Path And Reference Image Contracts

**Files:**
- Create: `tests/backend/integration/test_comic_graph_contract.py`

- [ ] **Step 1: Write failing graph contract tests**

Create `tests/backend/integration/test_comic_graph_contract.py` with the initial happy path and reference image tests:

```python
"""Compiled ComicGraph contract tests with fake image generation."""

from unittest.mock import AsyncMock, patch

import pytest

from app.graphs.comic_graph import build_comic_graph


def _make_config(settings):
    return {"configurable": {"settings": settings}}


def _comic_state(**overrides):
    state = {
        "slang": "Break a leg",
        "origin": "Western theater",
        "explanation": "Wish good luck before a performance.",
        "panel_count": 4,
        "panels": [
            {"scene": f"Scene {i + 1}", "dialogue": ""}
            for i in range(4)
        ],
    }
    state.update(overrides)
    return state


async def _collect_node_outputs(graph, inputs, settings):
    node_outputs = {}
    async for chunk in graph.astream(
        inputs,
        config=_make_config(settings),
        stream_mode="updates",
    ):
        for node_name, output in chunk.items():
            node_outputs[node_name] = output
    return node_outputs


@pytest.mark.asyncio
async def test_comic_graph_short_prompt_runs_prompt_comic_save(tmp_data_dir, mock_image_gen_b64):
    from app.config import Settings

    settings = Settings()

    with patch("app.nodes.comic_node.ImageGenClient") as MockClient:
        instance = MockClient.return_value
        instance.generate_from_text = AsyncMock(return_value=mock_image_gen_b64)
        instance.generate = AsyncMock(return_value="should-not-be-used")

        graph = build_comic_graph()
        outputs = await _collect_node_outputs(graph, _comic_state(), settings)

    assert list(outputs) == ["prompt_node", "comic_node", "save_node"]
    assert "comic_prompt" in outputs["prompt_node"]
    assert "image_base64" in outputs["comic_node"]
    assert outputs["save_node"]["comic_url"].startswith("/data/comics/")
    instance.generate_from_text.assert_called_once()
    instance.generate.assert_not_called()


@pytest.mark.asyncio
async def test_comic_graph_reference_image_uses_image_to_image(tmp_data_dir, mock_image_gen_b64):
    from app.config import Settings

    settings = Settings()

    with patch("app.nodes.comic_node.ImageGenClient") as MockClient:
        instance = MockClient.return_value
        instance.generate_from_text = AsyncMock(return_value="should-not-be-used")
        instance.generate = AsyncMock(return_value=mock_image_gen_b64)

        graph = build_comic_graph()
        result = await graph.ainvoke(
            _comic_state(reference_image="data:image/jpeg;base64,abc123"),
            config=_make_config(settings),
        )

    assert result["comic_url"].startswith("/data/comics/")
    instance.generate.assert_called_once()
    instance.generate_from_text.assert_not_called()
```

- [ ] **Step 2: Run tests to verify RED**

Run:

```bash
uv run pytest tests/backend/integration/test_comic_graph_contract.py -q
```

Expected before the file exists or before behavior is wired: fail due to missing file or failing contract. If current behavior already passes, record it as a characterization test and continue.

- [ ] **Step 3: Make minimal production changes only if required**

If tests fail due to behavior mismatch, limit changes to:

```text
backend/app/graphs/comic_graph.py
backend/app/nodes/comic_node.py
backend/app/nodes/prompt_node.py
```

- [ ] **Step 4: Verify GREEN**

Run:

```bash
uv run pytest tests/backend/integration/test_comic_graph_contract.py -q
```

Expected:

```text
2 passed
```

- [ ] **Step 5: Commit**

```bash
git add tests/backend/integration/test_comic_graph_contract.py backend/app/graphs/comic_graph.py backend/app/nodes/comic_node.py backend/app/nodes/prompt_node.py
git commit -m "test: add comic graph happy path contracts"
```

If no production files changed, only add the test file:

```bash
git add tests/backend/integration/test_comic_graph_contract.py
git commit -m "test: add comic graph happy path contracts"
```

---

### Task 5: Add ComicGraph Branch Contracts

**Files:**
- Modify: `tests/backend/integration/test_comic_graph_contract.py`

- [ ] **Step 1: Add condense branch and early-END tests**

Append these tests to `tests/backend/integration/test_comic_graph_contract.py`:

```python
@pytest.mark.asyncio
async def test_comic_graph_condenses_when_prompt_exceeds_token_limit(tmp_data_dir, mock_image_gen_b64):
    from app.config import Settings

    settings = Settings()

    with patch("app.graphs.comic_graph.count_tokens", return_value=9999), \
         patch("app.nodes.condense_node.LLMClient") as MockLLM, \
         patch("app.nodes.comic_node.ImageGenClient") as MockImage:
        MockLLM.return_value.chat = AsyncMock(side_effect=Exception("force fallback"))
        MockImage.return_value.generate_from_text = AsyncMock(return_value=mock_image_gen_b64)

        graph = build_comic_graph()
        outputs = await _collect_node_outputs(graph, _comic_state(), settings)

    assert list(outputs) == ["prompt_node", "condense_node", "comic_node", "save_node"]
    assert "comic_prompt" in outputs["condense_node"]
    assert outputs["save_node"]["history_id"]


@pytest.mark.asyncio
async def test_comic_graph_stops_after_prompt_errors(tmp_data_dir):
    from app.config import Settings
    import app.graphs.comic_graph as comic_graph_module

    settings = Settings()

    async def prompt_with_error(state, config):
        return {"errors": ["prompt failed"]}

    with patch.object(comic_graph_module, "prompt_node", prompt_with_error), \
         patch("app.nodes.comic_node.ImageGenClient") as MockImage:
        graph = build_comic_graph()
        outputs = await _collect_node_outputs(graph, _comic_state(), settings)

    assert list(outputs) == ["prompt_node"]
    assert outputs["prompt_node"]["errors"] == ["prompt failed"]
    MockImage.assert_not_called()


@pytest.mark.asyncio
async def test_comic_graph_stops_after_condense_errors(tmp_data_dir):
    from app.config import Settings
    import app.graphs.comic_graph as comic_graph_module

    settings = Settings()

    async def prompt_with_long_output(state, config):
        return {"comic_prompt": "x" * 5000}

    async def condense_with_error(state, config):
        return {"errors": ["condense failed"]}

    with patch.object(comic_graph_module, "prompt_node", prompt_with_long_output), \
         patch.object(comic_graph_module, "condense_node", condense_with_error), \
         patch.object(comic_graph_module, "count_tokens", return_value=9999), \
         patch("app.nodes.comic_node.ImageGenClient") as MockImage:
        graph = build_comic_graph()
        outputs = await _collect_node_outputs(graph, _comic_state(), settings)

    assert list(outputs) == ["prompt_node", "condense_node"]
    assert outputs["condense_node"]["errors"] == ["condense failed"]
    MockImage.assert_not_called()
```

- [ ] **Step 2: Run tests to verify RED**

Run:

```bash
uv run pytest tests/backend/integration/test_comic_graph_contract.py -q
```

Expected before fixes: failures if branch routing is wrong. Acceptable immediate pass means existing graph already honors the contract.

- [ ] **Step 3: Make minimal production changes only if required**

If the branch tests fail, limit production changes to:

```text
backend/app/graphs/comic_graph.py
```

Do not add test-only switches to production code.

- [ ] **Step 4: Verify GREEN**

Run:

```bash
uv run pytest tests/backend/integration/test_comic_graph_contract.py -q
```

Expected:

```text
5 passed
```

- [ ] **Step 5: Commit**

```bash
git add tests/backend/integration/test_comic_graph_contract.py backend/app/graphs/comic_graph.py
git commit -m "test: cover comic graph routing branches"
```

---

### Task 6: Strengthen Trace Contract Coverage

**Files:**
- Modify: `tests/backend/integration/test_trace_v2_integration.py`

- [ ] **Step 1: Add failing sanitize assertion**

In `TestComicTraceIntegration.test_comic_trace_saved`, after the node name assertions, add:

```python
comic_node = next(n for n in comic_trace["nodes"] if n["name"] == "comic_node")
image_output = comic_node["output"]["image_base64"]

assert image_output.startswith("<")
assert image_output.endswith(" chars>")
assert "data:image/png;base64," not in image_output
```

- [ ] **Step 2: Run test to verify RED or characterization**

Run:

```bash
uv run pytest tests/backend/integration/test_trace_v2_integration.py::TestComicTraceIntegration::test_comic_trace_saved -q
```

Expected:

- If sanitize is already working: test passes and documents the contract.
- If sanitize is broken: test fails because full base64 appears in trace output.

- [ ] **Step 3: Fix trace sanitization only if required**

If the test fails, update `backend/app/graphs/trace_collector.py` so `_sanitize()` replaces string values longer than 500 characters:

```python
def _sanitize(output: dict) -> dict:
    """Sanitize large fields in output (e.g. base64 images)."""
    if not output:
        return output
    sanitized = {}
    for k, v in output.items():
        if isinstance(v, str) and len(v) > 500:
            sanitized[k] = f"<{len(v)} chars>"
        else:
            sanitized[k] = v
    return sanitized
```

- [ ] **Step 4: Verify GREEN**

Run:

```bash
uv run pytest tests/backend/integration/test_trace_v2_integration.py -q
```

Expected:

```text
6 passed
```

- [ ] **Step 5: Commit**

```bash
git add tests/backend/integration/test_trace_v2_integration.py backend/app/graphs/trace_collector.py
git commit -m "test: assert trace output sanitizes large fields"
```

If only tests changed:

```bash
git add tests/backend/integration/test_trace_v2_integration.py
git commit -m "test: assert trace output sanitizes large fields"
```

---

### Task 7: Move Real API Tests Behind Explicit Live Gate

**Files:**
- Create: `tests/backend/live/__init__.py`
- Create: `tests/backend/live/test_live_smoke.py`
- Delete: `tests/backend/integration/test_real_api.py`

- [ ] **Step 1: Verify current integration collection includes real API tests**

Run:

```bash
uv run pytest tests/backend/integration/test_real_api.py --collect-only -q
```

Expected before this task: real API tests are collected from `tests/backend/integration/test_real_api.py`.

- [ ] **Step 2: Create live package**

Create empty file:

```text
tests/backend/live/__init__.py
```

- [ ] **Step 3: Create gated live smoke tests**

Create `tests/backend/live/test_live_smoke.py`:

```python
"""Opt-in live API smoke tests for LangGraph workflows.

These tests call real external APIs. They must never run unless
RUN_LIVE_API=1 is set explicitly.
"""

import os
import sys
from pathlib import Path

import pytest

_backend_dir = Path(__file__).resolve().parent.parent.parent.parent / "backend"
if str(_backend_dir) not in sys.path:
    sys.path.insert(0, str(_backend_dir))

from app.config import Settings

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        os.getenv("RUN_LIVE_API") != "1",
        reason="Set RUN_LIVE_API=1 to run real external API smoke tests",
    ),
]


def _has_script_key(settings: Settings) -> bool:
    return bool(settings.openai_api_key)


def _has_image_key(settings: Settings) -> bool:
    return bool(settings.qwen_image_apikey or settings.openrouter_image_apikey)


@pytest.fixture
def live_settings(tmp_path) -> Settings:
    os.environ["COMIC_STORAGE_DIR"] = str(tmp_path / "comics")
    os.environ["HISTORY_FILE"] = str(tmp_path / "history.json")
    os.environ["TRACE_DIR"] = str(tmp_path / "traces")
    os.environ["TRACE_ENABLED"] = "true"
    (tmp_path / "comics").mkdir(exist_ok=True)
    (tmp_path / "traces").mkdir(exist_ok=True)
    (tmp_path / "history.json").write_text("[]", encoding="utf-8")

    from app.dependencies import get_cached_settings
    get_cached_settings.cache_clear()
    yield Settings()
    get_cached_settings.cache_clear()


@pytest.mark.asyncio
async def test_live_script_graph_returns_valid_contract(live_settings):
    if not _has_script_key(live_settings):
        pytest.skip("Script API key is not configured")

    from app.graphs.script_graph import build_script_graph

    result = await build_script_graph().ainvoke(
        {"trigger": "ok_gesture"},
        config={"configurable": {"settings": live_settings}},
    )

    assert result["slang"]
    assert result["origin"]
    assert result["explanation"]
    assert 3 <= result["panel_count"] <= 6
    assert len(result["panels"]) == result["panel_count"]
    assert all(panel.get("scene") for panel in result["panels"])


@pytest.mark.asyncio
async def test_live_comic_graph_saves_image(live_settings):
    if not _has_image_key(live_settings):
        pytest.skip("Image generation API key is not configured")

    from pathlib import Path as LocalPath

    from app.graphs.comic_graph import build_comic_graph

    inputs = {
        "slang": "Break a leg",
        "origin": "Western theater",
        "explanation": "A phrase used to wish good luck before a performance.",
        "panel_count": 3,
        "panels": [
            {"scene": "A nervous actor waits backstage.", "dialogue": ""},
            {"scene": "A friend gives an encouraging gesture.", "dialogue": "Break a leg!"},
            {"scene": "The actor smiles under stage lights.", "dialogue": ""},
        ],
    }

    result = await build_comic_graph().ainvoke(
        inputs,
        config={"configurable": {"settings": live_settings}},
    )

    assert result["comic_url"].startswith("/data/comics/")
    assert result["thumbnail_url"].startswith("/data/comics/")
    assert result["history_id"]

    comic_path = LocalPath(live_settings.comic_storage_dir) / result["comic_url"].replace("/data/comics/", "")
    assert comic_path.exists()
```

- [ ] **Step 4: Remove old real API integration file**

Delete:

```text
tests/backend/integration/test_real_api.py
```

Do not leave real API tests in `tests/backend/integration`.

- [ ] **Step 5: Verify live tests skip by default**

Run:

```bash
uv run pytest tests/backend/live -q
```

Expected:

```text
2 skipped
```

- [ ] **Step 6: Verify fake integration collection no longer includes real API tests**

Run:

```bash
uv run pytest tests/backend/integration --collect-only -q
```

Expected: no tests from `test_real_api.py` are collected.

- [ ] **Step 7: Optionally run live smoke**

Only run this when the human explicitly accepts API cost:

```bash
RUN_LIVE_API=1 uv run pytest tests/backend/live -q -s
```

Expected with configured keys:

```text
passed
```

If keys are missing, expected:

```text
skipped
```

- [ ] **Step 8: Commit**

```bash
git add pyproject.toml tests/backend/live/__init__.py tests/backend/live/test_live_smoke.py
git rm tests/backend/integration/test_real_api.py
git commit -m "test: gate real api smoke tests behind live flag"
```

---

### Task 8: Update Test Documentation

**Files:**
- Modify: `tests/README.md`
- Modify: `README.md`

- [ ] **Step 1: Search for stale `8-12` documentation**

Run:

```bash
Select-String -Path README.md,tests\README.md -Pattern "8-12"
```

Expected before this task: stale matches exist in `README.md`.

- [ ] **Step 2: Update `README.md` wording**

Replace old script descriptions such as:

```text
8-12 panel script
```

with:

```text
3-6 panel script
```

Add or update backend test commands:

```markdown
# Backend unit tests
uv run pytest tests/backend/unit -q

# Backend fake integration tests, no real API calls
uv run pytest tests/backend/integration -m "not live" -q

# Live API smoke tests, opt-in only
RUN_LIVE_API=1 uv run pytest tests/backend/live -q -s
```

- [ ] **Step 3: Update `tests/README.md`**

Replace the testing section with:

```markdown
## 运行命令

### 后端单元测试

```bash
uv run pytest tests/backend/unit -q
```

### 后端 fake integration 测试

不调用真实 API，用 fake LLM / fake image provider 验证 compiled LangGraph、trace 和 HTTP 链路。

```bash
uv run pytest tests/backend/integration -m "not live" -q
```

### 后端 live API smoke 测试

默认跳过。只有显式设置 `RUN_LIVE_API=1` 时才会调用真实外部 API。

```bash
RUN_LIVE_API=1 uv run pytest tests/backend/live -q -s
```

### 前端单元测试

```bash
cd frontend && npx vitest run
```

### 前端 E2E 测试

```bash
cd frontend && npx playwright test
```

### 全链路手动 E2E

```bash
uv run python tests/e2e/e2e_test.py
```

前置条件：后端已启动，`.env` 已配置有效 API Key。
```

- [ ] **Step 4: Verify no stale `8-12` remains in active docs/tests**

Run:

```bash
Select-String -Path README.md,tests\README.md,tests\backend\*.py,tests\backend\unit\*.py,tests\backend\integration\*.py,tests\e2e\e2e_test.py -Pattern "8-12"
```

Expected:

```text
no output
```

- [ ] **Step 5: Commit**

```bash
git add README.md tests/README.md
git commit -m "docs: document langgraph test layers"
```

---

### Task 9: Final Verification

**Files:**
- No code edits expected.

- [ ] **Step 1: Run backend unit tests**

Run:

```bash
uv run pytest tests/backend/unit -q
```

Expected:

```text
passed
```

- [ ] **Step 2: Run fake integration tests**

Run:

```bash
uv run pytest tests/backend/integration -m "not live" -q
```

Expected:

```text
passed
```

- [ ] **Step 3: Verify live tests skip by default**

Run:

```bash
uv run pytest tests/backend/live -q
```

Expected:

```text
skipped
```

- [ ] **Step 4: Verify stale panel contract is gone**

Run:

```bash
Select-String -Path README.md,tests\README.md,tests\backend\*.py,tests\backend\unit\*.py,tests\backend\integration\*.py,tests\backend\live\*.py,tests\e2e\e2e_test.py -Pattern "8-12"
```

Expected:

```text
no output
```

- [ ] **Step 5: Inspect git status**

Run:

```bash
git status --short
```

Expected: only intentional changes from this plan are present. Do not revert unrelated pre-existing changes.

- [ ] **Step 6: Commit any final verification/doc cleanup**

Only if Step 5 shows intentional uncommitted changes:

```bash
git add <intentional-files>
git commit -m "test: finalize langgraph test strategy"
```

---

## Handoff Notes

- Treat `3-6` as the only valid `panel_count` contract.
- Do not run `RUN_LIVE_API=1` commands unless the human explicitly accepts external API cost.
- Do not report fake integration as live API verification.
- After each task, request review before continuing if using subagent-driven development.
- Existing unrelated worktree changes, especially replicate provider changes, must not be reverted or included in these commits.

