"""Trace V2 端到端集成测试 — 验证完整链路: API请求 → trace记录 → traces查询。

使用 mock LLM + mock ImageGen 避免真实 API 调用，专注测试 trace 链路本身。
测试 /api/generate SSE 端点的 trace 行为。
"""

import json
import os
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

_backend_dir = Path(__file__).resolve().parent.parent.parent.parent / "backend"
if str(_backend_dir) not in sys.path:
    sys.path.insert(0, str(_backend_dir))


def _clear_settings_cache():
    """Clear all settings-related lru_cache."""
    try:
        from app.dependencies import get_cached_settings
        get_cached_settings.cache_clear()
    except Exception:
        pass


def _setup_env(data_dir: Path, trace_enabled: bool = True):
    """Set environment variables for test."""
    os.environ["COMIC_STORAGE_DIR"] = str(data_dir / "comics")
    os.environ["HISTORY_FILE"] = str(data_dir / "history.json")
    os.environ["TRACE_DIR"] = str(data_dir / "traces")
    os.environ["TRACE_ENABLED"] = str(trace_enabled).lower()


def _cleanup_env():
    """Clean up environment variables."""
    for key in ["COMIC_STORAGE_DIR", "HISTORY_FILE", "TRACE_DIR", "TRACE_ENABLED"]:
        os.environ.pop(key, None)


# ── Helpers ────────────────────────────────────────────────────────────


def _make_fake_llm_stream(script_json: str):
    """Create a mock async generator for LLMClient.chat_stream."""
    from app.services.llm_client import StreamChunk

    async def _stream(**kwargs):
        yield StreamChunk(type="done", content=script_json, reasoning="")

    return _stream


def _make_mock_image_b64():
    """Valid PNG as base64 — large enough (>500 chars) to trigger trace sanitization."""
    from io import BytesIO
    from PIL import Image as PILImage
    import base64

    img = PILImage.new("RGB", (256, 256), "blue")
    buf = BytesIO()
    img.save(buf, format="PNG")
    raw = base64.b64encode(buf.getvalue()).decode("utf-8")
    return f"data:image/png;base64,{raw}"


def _parse_sse_events(text: str) -> list[dict]:
    """Parse SSE event text into list of {event, data} dicts."""
    events = []
    current_event = ""
    current_data = ""
    for line in text.split("\n"):
        if line.startswith("event: "):
            current_event = line[7:]
        elif line.startswith("data: "):
            current_data = line[6:]
        elif line == "" and current_event:
            try:
                data = json.loads(current_data)
            except json.JSONDecodeError:
                data = current_data
            events.append({"event": current_event, "data": data})
            current_event = ""
            current_data = ""
    return events


# ── Fixtures ────────────────────────────────────────────────────────────


_FAKE_SCRIPT_JSON = json.dumps({
    "slang": "Break a leg",
    "origin": "Western theater tradition",
    "explanation": "Used to wish good luck",
    "panel_count": 4,
    "panels": [
        {"scene": "A nervous actor paces.", "dialogue": "Narrator: \"Opening night...\""},
        {"scene": "Friends give thumbs up.", "dialogue": "Friend: \"You've got this!\""},
        {"scene": "Actor steps onto stage.", "dialogue": ""},
        {"scene": "Standing ovation!", "dialogue": "Narrator: \"Break a leg indeed.\""},
    ],
})


@pytest.fixture
def tmp_trace_env(tmp_path):
    """Set up temporary environment for trace testing."""
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "comics").mkdir()
    (data_dir / "traces").mkdir()
    (data_dir / "history.json").write_text("[]", encoding="utf-8")
    _setup_env(data_dir, trace_enabled=True)
    _clear_settings_cache()
    yield data_dir
    _cleanup_env()
    _clear_settings_cache()


@pytest.fixture
def mock_image_b64():
    """Valid PNG as base64."""
    return _make_mock_image_b64()


@pytest_asyncio.fixture
async def app_client(tmp_trace_env):
    """ASGI test client."""
    from app.main import create_app
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


def _read_traces_from_dir(trace_dir: Path) -> list[dict]:
    """Read all traces from JSONL files."""
    traces = []
    for jsonl_file in trace_dir.glob("*.jsonl"):
        with open(jsonl_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        traces.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass
    return traces


# ── Tests: Pipeline trace integration ────────────────────────────────────


class TestPipelineTraceIntegration:
    """Pipeline generation trace integration via /api/generate SSE."""

    @pytest.mark.asyncio
    async def test_pipeline_trace_saved_and_queryable(
        self, app_client, tmp_trace_env, mock_image_b64
    ):
        """Full chain: /api/generate → trace saved → /api/traces queryable."""
        with (
            patch("app.nodes.script_node.LLMClient") as MockLLM,
            patch("app.nodes.comic_node.ImageGenClient") as MockImageGen,
            patch("app.prompts.theme_packs.get_random_theme"),
        ):
            MockLLM.return_value.chat_stream = _make_fake_llm_stream(_FAKE_SCRIPT_JSON)
            MockImageGen.return_value.generate_from_text = AsyncMock(return_value=mock_image_b64)
            MockImageGen.return_value.generate = AsyncMock(return_value="should-not-be-used")

            resp = await app_client.post("/api/generate", json={})

        # SSE response — parse events
        assert resp.status_code == 200
        events = _parse_sse_events(resp.text)
        event_types = [e["event"] for e in events]
        assert "done" in event_types, f"Expected 'done' event, got: {event_types}"

        # Verify trace JSONL file
        traces = _read_traces_from_dir(tmp_trace_env / "traces")
        assert len(traces) >= 1

        # Find the pipeline trace
        pipeline_traces = [t for t in traces if t.get("flow_type") == "pipeline"]
        assert len(pipeline_traces) >= 1

        trace_data = pipeline_traces[0]
        assert trace_data["status"] == "success"
        assert len(trace_data["nodes"]) >= 1

        # Verify key nodes are recorded
        node_names = [n["name"] for n in trace_data["nodes"]]
        assert "script_node" in node_names
        assert "comic_node" in node_names
        assert "save_node" in node_names

        # Query via /api/traces
        traces_resp = await app_client.get("/api/traces")
        assert traces_resp.status_code == 200
        traces_body = traces_resp.json()
        assert traces_body["code"] == 0
        assert len(traces_body["data"]["traces"]) >= 1

    @pytest.mark.asyncio
    async def test_trace_filters_by_flow_type(
        self, app_client, tmp_trace_env, mock_image_b64
    ):
        """Verify flow_type filtering."""
        with (
            patch("app.nodes.script_node.LLMClient") as MockLLM,
            patch("app.nodes.comic_node.ImageGenClient") as MockImageGen,
            patch("app.prompts.theme_packs.get_random_theme"),
        ):
            MockLLM.return_value.chat_stream = _make_fake_llm_stream(_FAKE_SCRIPT_JSON)
            MockImageGen.return_value.generate_from_text = AsyncMock(return_value=mock_image_b64)
            MockImageGen.return_value.generate = AsyncMock(return_value="should-not-be-used")

            await app_client.post("/api/generate", json={})

        resp = await app_client.get("/api/traces?flow_type=pipeline")
        body = resp.json()
        assert body["code"] == 0
        for trace in body["data"]["traces"]:
            assert trace["flow_type"] == "pipeline"

        resp2 = await app_client.get("/api/traces?flow_type=script")
        body2 = resp2.json()
        assert len(body2["data"]["traces"]) == 0

    @pytest.mark.asyncio
    async def test_trace_id_not_found(self, app_client, tmp_trace_env):
        """Query non-existent trace_id."""
        resp = await app_client.get("/api/traces/nonexistent-id")
        body = resp.json()
        assert body["code"] == 40001
        assert body["data"] is None


# ── Tests: Comic trace integration (still via /api/generate-comic) ───────


class TestComicTraceIntegration:
    """Comic generation trace integration."""

    @pytest.mark.asyncio
    async def test_comic_trace_saved(
        self, app_client, tmp_trace_env, mock_image_b64
    ):
        """ComicGraph trace is saved with all nodes."""
        script_data = {
            "slang": "Test",
            "origin": "Test",
            "explanation": "Test",
            "panel_count": 4,
            "panels": [
                {"scene": f"Scene {i}", "dialogue": ""} for i in range(4)
            ],
        }

        with patch(
            "app.services.image_gen_client.ImageGenClient.generate_from_text",
            new_callable=AsyncMock,
            return_value=mock_image_b64,
        ):
            resp = await app_client.post("/api/generate-comic", json=script_data)

        assert resp.status_code == 200
        body = resp.json()
        assert body["code"] == 0

        trace_id = resp.headers.get("x-trace-id")
        assert trace_id is not None

        # Verify trace
        traces = _read_traces_from_dir(tmp_trace_env / "traces")
        comic_trace = next(t for t in traces if t["trace_id"] == trace_id)
        assert comic_trace["flow_type"] == "comic"
        assert comic_trace["status"] == "success"

        node_names = [n["name"] for n in comic_trace["nodes"]]
        assert "prompt_node" in node_names
        assert "comic_node" in node_names
        assert "save_node" in node_names

        # Verify trace sanitizes large image output
        comic_node = next(n for n in comic_trace["nodes"] if n["name"] == "comic_node")
        image_output = comic_node["output"]["image_base64"]
        assert image_output.startswith("<")
        assert image_output.endswith(" chars>")
        assert "data:image/png;base64," not in image_output


# ── Tests: Error trace ─────────────────────────────────────────────────


class TestPipelineTraceOnError:
    """Pipeline generation failure trace."""

    @pytest.mark.asyncio
    async def test_llm_error_creates_failed_trace(
        self, app_client, tmp_trace_env
    ):
        """LLM failure records status=failed in trace."""
        from app.services.llm_client import LLMTimeoutError

        async def _failing_stream(**kwargs):
            raise LLMTimeoutError("timeout")
            yield  # make it an async generator

        with (
            patch("app.nodes.script_node.LLMClient") as MockLLM,
            patch("app.prompts.theme_packs.get_random_theme"),
        ):
            MockLLM.return_value.chat_stream = _failing_stream

            resp = await app_client.post("/api/generate", json={})

        # SSE should contain error event
        events = _parse_sse_events(resp.text)
        error_events = [e for e in events if e["event"] == "error"]
        assert len(error_events) >= 1
        assert error_events[0]["data"]["code"] == 50001  # SCRIPT_LLM_FAILED

        # Trace should be recorded as failed
        traces = _read_traces_from_dir(tmp_trace_env / "traces")
        assert len(traces) >= 1
        failed = [t for t in traces if t["status"] == "failed"]
        assert len(failed) >= 1


# ── Tests: Trace disabled ──────────────────────────────────────────────


class TestTraceDisabled:
    """When trace_enabled=false, no traces are recorded."""

    @pytest.mark.asyncio
    async def test_no_trace_when_disabled(self, tmp_path):
        """trace disabled -> no trace files."""
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        (data_dir / "comics").mkdir()
        (data_dir / "traces").mkdir()
        (data_dir / "history.json").write_text("[]", encoding="utf-8")
        _setup_env(data_dir, trace_enabled=False)
        _clear_settings_cache()

        mock_image = _make_mock_image_b64()

        from app.main import create_app
        app = create_app()
        transport = ASGITransport(app=app)

        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            with (
                patch("app.nodes.script_node.LLMClient") as MockLLM,
                patch("app.nodes.comic_node.ImageGenClient") as MockImageGen,
                patch("app.prompts.theme_packs.get_random_theme"),
            ):
                MockLLM.return_value.chat_stream = _make_fake_llm_stream(_FAKE_SCRIPT_JSON)
                MockImageGen.return_value.generate_from_text = AsyncMock(return_value=mock_image)
                MockImageGen.return_value.generate = AsyncMock(return_value="should-not-be-used")

                resp = await ac.post("/api/generate", json={})

        # SSE should succeed (done event)
        events = _parse_sse_events(resp.text)
        assert any(e["event"] == "done" for e in events)

        # No trace files
        traces = _read_traces_from_dir(data_dir / "traces")
        assert len(traces) == 0

        _cleanup_env()
        _clear_settings_cache()
