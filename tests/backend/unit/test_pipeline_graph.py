"""Tests for PipelineGraph — unified script-to-comic LangGraph pipeline."""

import json
import pytest

from app.services.llm_client import StreamChunk


def test_pipeline_graph_compiles():
    """PipelineGraph should compile without errors."""
    from app.graphs.pipeline_graph import build_pipeline_graph
    graph = build_pipeline_graph()
    assert graph is not None


@pytest.mark.asyncio
async def test_pipeline_graph_short_prompt_happy_path(tmp_data_dir, mock_image_gen_b64):
    """Short prompt should route: script_node -> prompt_node -> comic_node -> save_node.

    When the built comic prompt is within the token limit, condense_node is skipped.
    """
    from app.config import Settings
    from app.graphs.pipeline_graph import build_pipeline_graph

    settings = Settings()

    mock_script = {
        "slang": "Test",
        "origin": "Test",
        "explanation": "Test",
        "panel_count": 3,
        "panels": [
            {"scene": "s1", "dialogue": "d1"},
            {"scene": "s2", "dialogue": "d2"},
            {"scene": "s3", "dialogue": "d3"},
        ],
    }

    import unittest.mock as mock
    with (
        mock.patch("app.nodes.script_node.LLMClient") as MockLLM,
        mock.patch("app.nodes.comic_node.ImageGenClient") as MockImg,
    ):
        async def _stream(**kwargs):
            yield StreamChunk(type="done", content=json.dumps(mock_script), reasoning="")

        MockLLM.return_value.chat_stream = _stream
        MockImg.return_value.generate_from_text = mock.AsyncMock(
            return_value=mock_image_gen_b64
        )
        MockImg.return_value.generate = mock.AsyncMock(return_value="unused")

        graph = build_pipeline_graph()
        result = await graph.ainvoke(
            {"trigger": "ok_gesture"},
            config={"configurable": {"settings": settings}},
        )

    assert result["slang"] == "Test"
    assert result["comic_url"].startswith("/data/comics/")
    assert result["history_id"]
