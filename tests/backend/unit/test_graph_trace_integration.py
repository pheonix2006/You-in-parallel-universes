"""Tests for trace_collector -- graph execution + local trace storage."""

import pytest

from app.graphs.pipeline_graph import build_pipeline_graph
from app.graphs.trace_collector import invoke_with_trace
from app.graphs.trace_store import TraceStore


# Minimal base64 PNG (1x1 white pixel) for save_node
_B64_PNG = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8"
    "/5+hHgAHggJ/PchI7wAAAABJRU5ErkJggg=="
)


@pytest.mark.asyncio
async def test_invoke_with_trace_saves_local_trace(tmp_data_dir):
    """invoke_with_trace executes pipeline graph and saves local trace."""
    from app.config import Settings
    settings = Settings()

    import unittest.mock as mock

    script_data = {
        "slang": "Test",
        "origin": "Test origin",
        "explanation": "Test explanation",
        "panel_count": 4,
        "panels": [{"scene": f"S{i}", "dialogue": ""} for i in range(4)],
    }

    async def _mock_script_node(state, config):
        return {
            "slang": script_data["slang"],
            "origin": script_data["origin"],
            "explanation": script_data["explanation"],
            "panel_count": script_data["panel_count"],
            "panels": script_data["panels"],
            "theme_id": "test",
            "theme_name_zh": "测试",
        }

    async def _mock_prompt_node(state, config):
        return {"comic_prompt": "A test comic prompt"}

    async def _mock_comic_node(state, config):
        return {"image_base64": _B64_PNG}

    async def _mock_save_node(state, config):
        return {
            "comic_url": "/data/comics/test.png",
            "thumbnail_url": "/data/comics/test_thumb.png",
            "history_id": "test-id",
        }

    with (
        mock.patch("app.graphs.pipeline_graph.script_node", _mock_script_node),
        mock.patch("app.graphs.pipeline_graph.prompt_node", _mock_prompt_node),
        mock.patch("app.graphs.pipeline_graph.comic_node", _mock_comic_node),
        mock.patch("app.graphs.pipeline_graph.save_node", _mock_save_node),
    ):
        graph = build_pipeline_graph()
        result, trace_id = await invoke_with_trace(
            graph, {"trigger": "ok"}, settings, flow_type="pipeline",
        )

    assert result["slang"] == "Test"
    assert trace_id.startswith("t-")

    # Verify local trace saved
    store = TraceStore(settings.trace_dir, settings.trace_retention_days)
    found = store.get_by_trace_id(trace_id)
    assert found is not None
    assert found.flow_type == "pipeline"
    assert found.status == "success"
    assert len(found.nodes) >= 1
