"""Tests for /api/generate unified SSE endpoint."""

import base64
import json
from io import BytesIO
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from PIL import Image

from app.services.llm_client import StreamChunk


def _parse_sse_events(text: str) -> list[dict]:
    """Parse SSE text into event list [{event, data}, ...]."""
    events = []
    current_event = None
    current_data = None
    for line in text.split("\n"):
        if line.startswith("event: "):
            current_event = line[7:]
        elif line.startswith("data: "):
            current_data = line[6:]
        elif line == "" and current_event and current_data:
            events.append({"event": current_event, "data": json.loads(current_data)})
            current_event = None
            current_data = None
    return events


def _make_png_b64() -> str:
    """Create a minimal valid PNG as base64 string with data URI prefix."""
    img = Image.new("RGB", (64, 64), "blue")
    buf = BytesIO()
    img.save(buf, format="PNG")
    return f"data:image/png;base64,{base64.b64encode(buf.getvalue()).decode()}"


@pytest.fixture
def setup_env(tmp_path):
    """Set up temp data directory and env vars for generate endpoint tests."""
    import os

    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "comics").mkdir()
    (data_dir / "traces").mkdir()
    (data_dir / "history.json").write_text("[]")
    os.environ["COMIC_STORAGE_DIR"] = str(data_dir / "comics")
    os.environ["HISTORY_FILE"] = str(data_dir / "history.json")
    os.environ["TRACE_DIR"] = str(data_dir / "traces")
    os.environ["TRACE_ENABLED"] = "true"
    os.environ["OPENAI_API_KEY"] = "test"
    os.environ["QWEN_IMAGE_APIKEY"] = "test"
    from app.dependencies import get_cached_settings
    get_cached_settings.cache_clear()
    yield data_dir
    for k in ["COMIC_STORAGE_DIR", "HISTORY_FILE", "TRACE_DIR", "TRACE_ENABLED"]:
        os.environ.pop(k, None)


@pytest.mark.asyncio
async def test_generate_endpoint_returns_sse_stream(setup_env):
    """POST /api/generate should return SSE with theme + script + comic + done events."""
    from app.main import create_app

    mock_script = json.dumps({
        "slang": "Break a leg",
        "origin": "Western",
        "explanation": "Good luck",
        "panel_count": 3,
        "panels": [
            {"scene": "s1", "dialogue": "d1"},
            {"scene": "s2", "dialogue": "d2"},
            {"scene": "s3", "dialogue": "d3"},
        ],
    })

    fake_image = _make_png_b64()

    async def fake_chat_stream(**kwargs):
        yield StreamChunk(type="done", content=mock_script, reasoning="thinking text")

    with (
        patch("app.nodes.script_node.LLMClient") as MockLLM,
        patch("app.nodes.comic_node.ImageGenClient") as MockImg,
        patch("app.nodes.script_node.get_random_theme") as MockTheme,
    ):
        MockLLM.return_value.chat_stream = fake_chat_stream
        MockImg.return_value.generate_from_text = AsyncMock(return_value=fake_image)
        MockImg.return_value.generate = AsyncMock(return_value="unused")
        MockTheme.return_value = {
            "id": "cyberpunk",
            "name_zh": "赛博朋克",
            "world_setting": "neon city",
            "visual_style": "neon style",
        }

        app = create_app()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            resp = await ac.post("/api/generate", json={"captured_image": ""})

    assert resp.status_code == 200
    assert "text/event-stream" in resp.headers.get("content-type", "")

    events = _parse_sse_events(resp.text)
    event_types = [e["event"] for e in events]

    assert "theme" in event_types
    assert "script" in event_types
    assert "comic" in event_types
    assert "done" in event_types


@pytest.mark.asyncio
async def test_generate_endpoint_emits_thinking_events(setup_env):
    """POST /api/generate should emit thinking events between theme and script."""
    from app.main import create_app

    mock_script = json.dumps({
        "slang": "Hit the hay",
        "origin": "English",
        "explanation": "Go to sleep",
        "panel_count": 3,
        "panels": [
            {"scene": "s1", "dialogue": "d1"},
            {"scene": "s2", "dialogue": "d2"},
            {"scene": "s3", "dialogue": "d3"},
        ],
    })

    fake_image = _make_png_b64()

    async def fake_chat_stream(**kwargs):
        yield StreamChunk(type="thinking", text="Let me think...")
        yield StreamChunk(type="thinking", text=" about idioms")
        yield StreamChunk(type="done", content=mock_script, reasoning="Let me think... about idioms")

    with (
        patch("app.nodes.script_node.LLMClient") as MockLLM,
        patch("app.nodes.comic_node.ImageGenClient") as MockImg,
        patch("app.nodes.script_node.get_random_theme") as MockTheme,
    ):
        MockLLM.return_value.chat_stream = fake_chat_stream
        MockImg.return_value.generate_from_text = AsyncMock(return_value=fake_image)
        MockImg.return_value.generate = AsyncMock(return_value="unused")
        MockTheme.return_value = {
            "id": "cyberpunk",
            "name_zh": "赛博朋克",
            "world_setting": "neon city",
            "visual_style": "neon style",
        }

        app = create_app()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            resp = await ac.post("/api/generate", json={"captured_image": ""})

    assert resp.status_code == 200
    events = _parse_sse_events(resp.text)
    event_types = [e["event"] for e in events]

    assert "thinking" in event_types
    # Verify order: theme before thinking, thinking before script
    theme_idx = event_types.index("theme")
    thinking_idx = event_types.index("thinking")
    script_idx = event_types.index("script")
    assert theme_idx < thinking_idx < script_idx


@pytest.mark.asyncio
async def test_generate_endpoint_emits_error_on_llm_failure(setup_env):
    """POST /api/generate should emit SSE error when LLM streaming fails."""
    from app.main import create_app

    async def error_stream(**kwargs):
        yield StreamChunk(type="error", text="API timeout")

    with (
        patch("app.nodes.script_node.LLMClient") as MockLLM,
        patch("app.nodes.script_node.get_random_theme") as MockTheme,
    ):
        MockLLM.return_value.chat_stream = error_stream
        MockTheme.return_value = {
            "id": "cyberpunk",
            "name_zh": "赛博朋克",
            "world_setting": "neon city",
            "visual_style": "neon style",
        }

        app = create_app()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            resp = await ac.post("/api/generate", json={"captured_image": ""})

    assert resp.status_code == 200
    events = _parse_sse_events(resp.text)
    error_events = [e for e in events if e["event"] == "error"]
    assert len(error_events) >= 1
    # script_node wraps LLM stream errors as ValueError -> INTERNAL_ERROR
    assert error_events[0]["data"]["code"] == 50007  # INTERNAL_ERROR


@pytest.mark.asyncio
async def test_generate_endpoint_comic_event_has_urls(setup_env):
    """POST /api/generate comic event should contain comic_url and thumbnail_url."""
    from app.main import create_app

    mock_script = json.dumps({
        "slang": "Piece of cake",
        "origin": "English",
        "explanation": "Very easy",
        "panel_count": 3,
        "panels": [
            {"scene": "s1", "dialogue": "d1"},
            {"scene": "s2", "dialogue": "d2"},
            {"scene": "s3", "dialogue": "d3"},
        ],
    })

    fake_image = _make_png_b64()

    async def fake_chat_stream(**kwargs):
        yield StreamChunk(type="done", content=mock_script, reasoning="")

    with (
        patch("app.nodes.script_node.LLMClient") as MockLLM,
        patch("app.nodes.comic_node.ImageGenClient") as MockImg,
        patch("app.nodes.script_node.get_random_theme") as MockTheme,
    ):
        MockLLM.return_value.chat_stream = fake_chat_stream
        MockImg.return_value.generate_from_text = AsyncMock(return_value=fake_image)
        MockImg.return_value.generate = AsyncMock(return_value="unused")
        MockTheme.return_value = {
            "id": "cyberpunk",
            "name_zh": "赛博朋克",
            "world_setting": "neon city",
            "visual_style": "neon style",
        }

        app = create_app()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            resp = await ac.post("/api/generate", json={"captured_image": ""})

    assert resp.status_code == 200
    events = _parse_sse_events(resp.text)
    comic_event = next((e for e in events if e["event"] == "comic"), None)
    assert comic_event is not None
    assert "comic_url" in comic_event["data"]
    assert "thumbnail_url" in comic_event["data"]
    assert "history_id" in comic_event["data"]


@pytest.mark.asyncio
async def test_generate_endpoint_passes_theme_id(setup_env):
    """POST /api/generate with theme_id should emit theme event with that id."""
    from app.main import create_app

    mock_script = json.dumps({
        "slang": "Break a leg",
        "origin": "Western",
        "explanation": "Good luck",
        "panel_count": 3,
        "panels": [
            {"scene": "s1", "dialogue": "d1"},
            {"scene": "s2", "dialogue": "d2"},
            {"scene": "s3", "dialogue": "d3"},
        ],
    })

    fake_image = _make_png_b64()

    async def fake_chat_stream(**kwargs):
        yield StreamChunk(type="done", content=mock_script, reasoning="")

    with (
        patch("app.nodes.script_node.LLMClient") as MockLLM,
        patch("app.nodes.comic_node.ImageGenClient") as MockImg,
    ):
        MockLLM.return_value.chat_stream = fake_chat_stream
        MockImg.return_value.generate_from_text = AsyncMock(return_value=fake_image)
        MockImg.return_value.generate = AsyncMock(return_value="unused")

        app = create_app()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            resp = await ac.post("/api/generate", json={
                "captured_image": "",
                "theme_id": "ghibli",
            })

    assert resp.status_code == 200
    events = _parse_sse_events(resp.text)
    theme_events = [e for e in events if e["event"] == "theme"]
    assert len(theme_events) == 1
    assert theme_events[0]["data"]["theme_id"] == "ghibli"
