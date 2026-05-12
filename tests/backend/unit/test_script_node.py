"""Tests for script_node — LangGraph node for script generation (streaming version).

Uses get_stream_writer() for custom SSE events, chat_stream() for LLM call.
"""

import json
from contextlib import ExitStack
from unittest.mock import MagicMock, patch

import pytest

from app.nodes.script_node import script_node
from app.services.llm_client import StreamChunk


def _make_config(settings):
    return {"configurable": {"settings": settings}}


def _mock_stream(content: str):
    """Create an async generator that yields a single StreamChunk(type='done').

    No 'self' parameter — assigned directly as a bound method on a mock instance.
    """
    async def _stream(**kwargs):
        yield StreamChunk(type="done", content=content, reasoning="")
    return _stream


def _mock_stream_with_capture(content: str, capture: dict):
    """Create a stream mock that captures chat_stream kwargs into *capture*."""
    async def _stream(**kwargs):
        capture.update(kwargs)
        yield StreamChunk(type="done", content=content, reasoning="")
    return _stream


def _patches(*extra):
    """Common patches: get_stream_writer -> no-op writer, plus caller-supplied."""
    return [
        patch("app.nodes.script_node.get_stream_writer", return_value=MagicMock()),
        *extra,
    ]


@pytest.mark.asyncio
async def test_script_node_valid_response_returns_state_update(tmp_data_dir):
    """script_node returns script data on valid LLM streaming response."""
    from app.config import Settings
    settings = Settings()
    mock_data = {
        "slang": "Break a leg",
        "origin": "Western theater",
        "explanation": "Good luck wish",
        "panel_count": 4,
        "panels": [{"scene": f"Scene {i}", "dialogue": ""} for i in range(4)],
    }

    with ExitStack() as stack:
        for p in _patches(patch("app.nodes.script_node.LLMClient")):
            stack.enter_context(p)
        from app.nodes import script_node as mod
        mod.LLMClient.return_value.chat_stream = _mock_stream(json.dumps(mock_data))

        result = await script_node(
            {"trigger": "ok_gesture", "theme_id": "cyberpunk"},
            _make_config(settings),
        )

    assert result["slang"] == "Break a leg"
    assert result["panel_count"] == 4
    assert len(result["panels"]) == 4
    assert result["theme_id"] == "cyberpunk"
    assert result["theme_name_zh"] == "赛博朋克"


@pytest.mark.asyncio
async def test_script_node_invalid_panel_count_raises_value_error(tmp_data_dir):
    """script_node raises ValueError when panel_count is outside 3-6."""
    from app.config import Settings
    settings = Settings()
    mock_data = {
        "slang": "Test",
        "origin": "Test",
        "explanation": "Test",
        "panel_count": 2,
        "panels": [{"scene": "A", "dialogue": ""}],
    }

    with ExitStack() as stack:
        for p in _patches(patch("app.nodes.script_node.LLMClient")):
            stack.enter_context(p)
        from app.nodes import script_node as mod
        mod.LLMClient.return_value.chat_stream = _mock_stream(json.dumps(mock_data))

        with pytest.raises(ValueError, match="Invalid panel_count"):
            await script_node(
                {"trigger": "ok_gesture", "theme_id": "cyberpunk"},
                _make_config(settings),
            )


@pytest.mark.asyncio
async def test_script_node_panel_count_mismatch_raises_value_error(tmp_data_dir):
    """script_node raises ValueError when panels length != panel_count."""
    from app.config import Settings
    settings = Settings()
    mock_data = {
        "slang": "Test",
        "origin": "Test",
        "explanation": "Test",
        "panel_count": 4,
        "panels": [{"scene": "A", "dialogue": ""}],  # only 1 panel
    }

    with ExitStack() as stack:
        for p in _patches(patch("app.nodes.script_node.LLMClient")):
            stack.enter_context(p)
        from app.nodes import script_node as mod
        mod.LLMClient.return_value.chat_stream = _mock_stream(json.dumps(mock_data))

        with pytest.raises(ValueError, match="panels length"):
            await script_node(
                {"trigger": "ok_gesture", "theme_id": "cyberpunk"},
                _make_config(settings),
            )


@pytest.mark.asyncio
async def test_script_node_valid_6_panels(tmp_data_dir):
    """script_node accepts 6 panels (upper bound)."""
    from app.config import Settings
    settings = Settings()
    mock_data = {
        "slang": "Test",
        "origin": "Test",
        "explanation": "Test",
        "panel_count": 6,
        "panels": [{"scene": f"S{i}", "dialogue": ""} for i in range(6)],
    }

    with ExitStack() as stack:
        for p in _patches(patch("app.nodes.script_node.LLMClient")):
            stack.enter_context(p)
        from app.nodes import script_node as mod
        mod.LLMClient.return_value.chat_stream = _mock_stream(json.dumps(mock_data))

        result = await script_node(
            {"trigger": "ok_gesture", "theme_id": "cyberpunk"},
            _make_config(settings),
        )

    assert result["panel_count"] == 6
    assert len(result["panels"]) == 6


@pytest.mark.asyncio
async def test_script_node_with_theme_id_injects_world_setting(tmp_data_dir):
    """theme_id 存在时 prompt 包含对应的 world_setting。"""
    from app.config import Settings
    settings = Settings()
    mock_data = {"slang": "Test", "origin": "T", "explanation": "T",
                 "panel_count": 4, "panels": [{"scene": f"S{i}", "dialogue": ""} for i in range(4)]}
    captured = {}

    with ExitStack() as stack:
        for p in _patches(patch("app.nodes.script_node.LLMClient")):
            stack.enter_context(p)
        from app.nodes import script_node as mod
        mod.LLMClient.return_value.chat_stream = _mock_stream_with_capture(
            json.dumps(mock_data), captured
        )

        result = await script_node(
            {"trigger": "ok_gesture", "theme_id": "cyberpunk"},
            _make_config(settings),
        )

    assert "neon-lit megacity" in captured["system_prompt"]
    assert "世界设定" in captured["system_prompt"]
    assert result["slang"] == "Test"
    assert result["theme_id"] == "cyberpunk"


@pytest.mark.asyncio
async def test_script_node_with_unknown_theme_id_falls_back_to_random(tmp_data_dir):
    """theme_id 不存在时回退到 get_random_theme。"""
    from app.config import Settings
    settings = Settings()
    mock_data = {"slang": "Test", "origin": "T", "explanation": "T",
                 "panel_count": 4, "panels": [{"scene": f"S{i}", "dialogue": ""} for i in range(4)]}

    with ExitStack() as stack:
        for p in _patches(
            patch("app.nodes.script_node.get_random_theme"),
            patch("app.nodes.script_node.LLMClient"),
        ):
            stack.enter_context(p)
        from app.nodes import script_node as mod
        mock_random = mod.get_random_theme
        mock_random.return_value = {"id": "ghibli", "name_zh": "吉卜力", "world_setting": "Ghibli world", "visual_style": "Ghibli style"}
        mod.LLMClient.return_value.chat_stream = _mock_stream(json.dumps(mock_data))

        result = await script_node(
            {"trigger": "ok_gesture", "theme_id": "nonexistent"},
            _make_config(settings),
        )

    assert result["theme_id"] == "ghibli"
    mock_random.assert_called_once()


@pytest.mark.asyncio
async def test_script_node_without_theme_id_uses_random(tmp_data_dir):
    """无 theme_id 时使用 get_random_theme。"""
    from app.config import Settings
    settings = Settings()
    mock_data = {"slang": "Test", "origin": "T", "explanation": "T",
                 "panel_count": 4, "panels": [{"scene": f"S{i}", "dialogue": ""} for i in range(4)]}

    with ExitStack() as stack:
        for p in _patches(
            patch("app.nodes.script_node.get_random_theme"),
            patch("app.nodes.script_node.LLMClient"),
        ):
            stack.enter_context(p)
        from app.nodes import script_node as mod
        mock_random = mod.get_random_theme
        mock_random.return_value = {"id": "pokemon", "name_zh": "宝可梦", "world_setting": "Pokemon world", "visual_style": "Pokemon style"}
        mod.LLMClient.return_value.chat_stream = _mock_stream(json.dumps(mock_data))

        result = await script_node({"trigger": "ok_gesture"}, _make_config(settings))

    assert result["theme_id"] == "pokemon"
    mock_random.assert_called_once()


@pytest.mark.asyncio
async def test_script_node_empty_content_raises(tmp_data_dir):
    """LLM returns done chunk with empty content raises ValueError."""
    from app.config import Settings
    settings = Settings()

    async def empty_stream(**kwargs):
        yield StreamChunk(type="done", content="", reasoning="")

    with ExitStack() as stack:
        for p in _patches(patch("app.nodes.script_node.LLMClient")):
            stack.enter_context(p)
        from app.nodes import script_node as mod
        mod.LLMClient.return_value.chat_stream = empty_stream

        with pytest.raises(ValueError, match="empty content"):
            await script_node(
                {"trigger": "ok_gesture", "theme_id": "cyberpunk"},
                _make_config(settings),
            )


@pytest.mark.asyncio
async def test_script_node_error_chunk_raises(tmp_data_dir):
    """LLM error chunk raises ValueError."""
    from app.config import Settings
    settings = Settings()

    async def error_stream(**kwargs):
        yield StreamChunk(type="error", text="API timeout")

    with ExitStack() as stack:
        for p in _patches(patch("app.nodes.script_node.LLMClient")):
            stack.enter_context(p)
        from app.nodes import script_node as mod
        mod.LLMClient.return_value.chat_stream = error_stream

        with pytest.raises(ValueError, match="LLM streaming error"):
            await script_node(
                {"trigger": "ok_gesture", "theme_id": "cyberpunk"},
                _make_config(settings),
            )


@pytest.mark.asyncio
async def test_script_node_thinking_chunk_emits_event(tmp_data_dir):
    """script_node emits 'thinking' events via stream writer."""
    from app.config import Settings
    settings = Settings()
    mock_data = {
        "slang": "Break a leg",
        "origin": "Western theater",
        "explanation": "Good luck wish",
        "panel_count": 4,
        "panels": [{"scene": f"Scene {i}", "dialogue": ""} for i in range(4)],
    }

    async def _thinking_then_done(**kwargs):
        yield StreamChunk(type="thinking", text="Let me think about this...")
        yield StreamChunk(type="thinking", text="Creating a fun story...")
        yield StreamChunk(type="done", content=json.dumps(mock_data), reasoning="thought process")

    writer_calls = []

    def _fake_writer():
        def _write(data):
            writer_calls.append(data)
        return _write

    with ExitStack() as stack:
        for p in [
            patch("app.nodes.script_node.get_stream_writer", side_effect=_fake_writer),
            patch("app.nodes.script_node.LLMClient"),
        ]:
            stack.enter_context(p)
        from app.nodes import script_node as mod
        mod.LLMClient.return_value.chat_stream = _thinking_then_done

        result = await script_node(
            {"trigger": "ok_gesture", "theme_id": "cyberpunk"},
            _make_config(settings),
        )

    # Check thinking events were emitted
    thinking_events = [c for c in writer_calls if c.get("event") == "thinking"]
    assert len(thinking_events) == 2
    assert thinking_events[0]["text"] == "Let me think about this..."
    assert thinking_events[1]["text"] == "Creating a fun story..."

    # Check theme event was emitted
    theme_events = [c for c in writer_calls if c.get("event") == "theme"]
    assert len(theme_events) == 1
    assert theme_events[0]["theme_id"] == "cyberpunk"

    # Check script event was emitted
    script_events = [c for c in writer_calls if c.get("event") == "script"]
    assert len(script_events) == 1
    assert script_events[0]["slang"] == "Break a leg"
