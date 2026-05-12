"""PipelineGraph contract tests — compiled graph with fake LLM + ImageGen responses.

Tests the unified PipelineGraph:
    START → script_node → prompt_node → [condense_node] → comic_node → save_node → END

Uses mocked LLMClient.chat_stream and ImageGenClient to validate contract invariants
without real API calls.
"""

import base64
import json
import os
from io import BytesIO
from unittest.mock import AsyncMock, patch

import pytest
from PIL import Image

from app.config import Settings
from app.graphs.pipeline_graph import build_pipeline_graph
from app.services.llm_client import StreamChunk


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_settings(tmp_path) -> Settings:
    """Create a Settings instance pointing to tmp directories."""
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "comics").mkdir(exist_ok=True)
    (data_dir / "history.json").write_text("[]", encoding="utf-8")
    (data_dir / "traces").mkdir(exist_ok=True)

    env_vars = {
        "COMIC_STORAGE_DIR": str(data_dir / "comics"),
        "HISTORY_FILE": str(data_dir / "history.json"),
        "TRACE_DIR": str(data_dir / "traces"),
        "TRACE_ENABLED": "false",
        "OPENAI_API_KEY": "test-key",
        "QWEN_IMAGE_APIKEY": "test-key",
    }
    for k, v in env_vars.items():
        os.environ[k] = v

    from app.dependencies import get_cached_settings
    get_cached_settings.cache_clear()

    return Settings()


def _make_llm_json(panel_count: int, panels_count: int | None = None) -> str:
    """Build a fake LLM JSON response with the given panel configuration."""
    if panels_count is None:
        panels_count = panel_count

    panels = []
    for i in range(panels_count):
        panels.append({
            "scene": f"Scene description for panel {i + 1}.",
            "dialogue": f"Character: 'Line {i + 1}'",
        })

    return json.dumps({
        "slang": "Test Slang",
        "origin": "Test Origin",
        "explanation": "Test Explanation",
        "panel_count": panel_count,
        "panels": panels,
    })


def _make_fake_image_data_uri() -> str:
    """Return a small valid PNG as a data:image URI string."""
    img = Image.new("RGB", (64, 64), "blue")
    buf = BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
    return f"data:image/png;base64,{b64}"


def _make_stream_done_chunk(content: str) -> AsyncMock:
    """Create a mock async generator that yields a single 'done' StreamChunk."""
    async def _stream(**kwargs):
        yield StreamChunk(type="done", content=content, reasoning="")

    return _stream


async def _collect_node_outputs(graph, inputs, config) -> dict[str, dict]:
    """Collect node execution order and outputs via astream(stream_mode='updates')."""
    node_outputs = {}
    async for chunk in graph.astream(inputs, config, stream_mode="updates"):
        for node_name, output in chunk.items():
            node_outputs[node_name] = output
    return node_outputs


# ---------------------------------------------------------------------------
# Contract tests
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("panel_count", [3, 4, 6])
@pytest.mark.asyncio
async def test_pipeline_graph_accepts_valid_panel_counts(tmp_path, panel_count):
    """PipelineGraph should succeed for valid panel_count values (3, 4, 6)."""
    settings = _make_settings(tmp_path)
    fake_content = _make_llm_json(panel_count)
    fake_image = _make_fake_image_data_uri()

    with (
        patch("app.nodes.script_node.LLMClient") as MockLLM,
        patch("app.nodes.comic_node.ImageGenClient") as MockImageGen,
        patch("app.prompts.theme_packs.get_random_theme"),
    ):
        # Mock LLM chat_stream
        MockLLM.return_value.chat_stream = _make_stream_done_chunk(fake_content)
        # Mock image gen
        MockImageGen.return_value.generate_from_text = AsyncMock(return_value=fake_image)
        MockImageGen.return_value.generate = AsyncMock(return_value="should-not-be-used")

        graph = build_pipeline_graph()
        result = await graph.ainvoke(
            {"trigger": "ok_gesture"},
            config={"configurable": {"settings": settings}},
        )

    assert result["slang"] == "Test Slang"
    assert result["panel_count"] == panel_count
    assert len(result["panels"]) == panel_count
    assert result["origin"] == "Test Origin"
    assert result["explanation"] == "Test Explanation"
    # Verify save_node produced output
    assert result["comic_url"].startswith("/data/comics/")
    assert result["history_id"]


@pytest.mark.asyncio
async def test_pipeline_graph_rejects_invalid_panel_count(tmp_path):
    """PipelineGraph should raise ValueError when panel_count=2 (below min=3)."""
    settings = _make_settings(tmp_path)
    fake_content = _make_llm_json(panel_count=2)

    with (
        patch("app.nodes.script_node.LLMClient") as MockLLM,
        patch("app.prompts.theme_packs.get_random_theme"),
    ):
        MockLLM.return_value.chat_stream = _make_stream_done_chunk(fake_content)

        graph = build_pipeline_graph()
        with pytest.raises(Exception):
            # ValueError from validate_and_finalize propagates through graph
            await graph.ainvoke(
                {"trigger": "ok_gesture"},
                config={"configurable": {"settings": settings}},
            )


@pytest.mark.asyncio
async def test_pipeline_graph_rejects_panel_count_mismatch(tmp_path):
    """PipelineGraph should raise ValueError when panels length != panel_count."""
    settings = _make_settings(tmp_path)
    # panel_count=4 but only 3 panels
    fake_content = _make_llm_json(panel_count=4, panels_count=3)

    with (
        patch("app.nodes.script_node.LLMClient") as MockLLM,
        patch("app.prompts.theme_packs.get_random_theme"),
    ):
        MockLLM.return_value.chat_stream = _make_stream_done_chunk(fake_content)

        graph = build_pipeline_graph()
        with pytest.raises(Exception):
            await graph.ainvoke(
                {"trigger": "ok_gesture"},
                config={"configurable": {"settings": settings}},
            )


@pytest.mark.asyncio
async def test_pipeline_graph_short_prompt_runs_all_nodes(tmp_path):
    """Short prompt routes through all nodes: script -> prompt -> comic -> save (skip condense)."""
    settings = _make_settings(tmp_path)
    fake_content = _make_llm_json(4)
    fake_image = _make_fake_image_data_uri()

    with (
        patch("app.nodes.script_node.LLMClient") as MockLLM,
        patch("app.nodes.comic_node.ImageGenClient") as MockImageGen,
        patch("app.prompts.theme_packs.get_random_theme"),
    ):
        MockLLM.return_value.chat_stream = _make_stream_done_chunk(fake_content)
        MockImageGen.return_value.generate_from_text = AsyncMock(return_value=fake_image)
        MockImageGen.return_value.generate = AsyncMock(return_value="should-not-be-used")

        graph = build_pipeline_graph()
        node_outputs = await _collect_node_outputs(
            graph,
            {"trigger": "ok_gesture"},
            {"configurable": {"settings": settings}},
        )

    # Expected node order: script_node -> prompt_node -> comic_node -> save_node
    assert list(node_outputs.keys()) == [
        "script_node", "prompt_node", "comic_node", "save_node",
    ]

    # Verify generate_from_text called (no reference image)
    MockImageGen.return_value.generate_from_text.assert_awaited_once()
    MockImageGen.return_value.generate.assert_not_awaited()

    # Verify save_node output
    save_output = node_outputs["save_node"]
    assert save_output["comic_url"].startswith("/data/comics/")
    assert save_output["thumbnail_url"].startswith("/data/comics/")
    assert "_thumb" in save_output["thumbnail_url"]
    assert save_output["history_id"]
