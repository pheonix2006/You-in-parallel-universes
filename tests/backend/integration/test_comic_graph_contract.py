"""ComicGraph contract tests -- compiled graph happy path + reference image + sensitive retry.

Tests the compiled ComicGraph pipeline:
    START -> prompt_node -> comic_node -> [save_node | revise_node -> prompt_node -> ...]

Uses mocked ImageGenClient to validate contract invariants without real API calls.
"""

import base64
import json
import os

import pytest
from io import BytesIO
from unittest.mock import AsyncMock, patch

from PIL import Image

from app.config import Settings
from app.graphs.comic_graph import build_comic_graph
from app.services.llm_client import LLMClient as _RealLLMClient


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

    # Clear cached settings so new env vars take effect
    from app.dependencies import get_cached_settings
    get_cached_settings.cache_clear()

    return Settings()


def _make_fake_image_data_uri() -> str:
    """Return a small valid PNG as a data:image URI string."""
    img = Image.new("RGB", (64, 64), "blue")
    buf = BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
    return f"data:image/png;base64,{b64}"


def _make_comic_inputs(reference_image: str = "") -> dict:
    """Build valid comic state inputs (4 panels)."""
    return {
        "slang": "Break a leg",
        "origin": "Western theater tradition",
        "explanation": "Used to wish good luck before a performance",
        "panel_count": 4,
        "panels": [
            {
                "scene": "A nervous actor paces backstage, clutching a crumpled script.",
                "dialogue": "Narrator: 'It was opening night...'",
            },
            {
                "scene": "Friends gather around the actor, giving thumbs up.",
                "dialogue": "Friend: 'You got this!'",
            },
            {
                "scene": "The actor steps onto the stage under a bright spotlight.",
                "dialogue": "",
            },
            {
                "scene": "Standing ovation! Confetti falls.",
                "dialogue": "Narrator: 'Break a leg indeed.'",
            },
        ],
        "reference_image": reference_image,
    }


async def _collect_node_outputs(graph, inputs, config) -> dict[str, dict]:
    """Collect node execution order and outputs via astream(stream_mode='updates')."""
    node_outputs = {}
    async for chunk in graph.astream(inputs, config, stream_mode="updates"):
        for node_name, output in chunk.items():
            node_outputs[node_name] = output
    return node_outputs


# ---------------------------------------------------------------------------
# Test 1: text-only prompt -> prompt_node -> comic_node -> save_node
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_comic_graph_short_prompt_runs_prompt_comic_save(tmp_path):
    """Text-only input routes through prompt_node -> comic_node -> save_node.

    Expected node order: prompt_node -> comic_node -> save_node
    """
    settings = _make_settings(tmp_path)
    graph = build_comic_graph()
    fake_image = _make_fake_image_data_uri()

    with patch("app.nodes.comic_node.ImageGenClient") as MockClient:
        instance = MockClient.return_value
        instance.generate_from_text = AsyncMock(return_value=fake_image)
        instance.generate = AsyncMock(return_value="should-not-be-used")

        inputs = _make_comic_inputs(reference_image="")
        config = {"configurable": {"settings": settings}}

        node_outputs = await _collect_node_outputs(graph, inputs, config)

    # Assert node execution order
    assert list(node_outputs.keys()) == ["prompt_node", "comic_node", "save_node"]

    # Assert generate_from_text called once, generate NOT called
    instance.generate_from_text.assert_awaited_once()
    instance.generate.assert_not_awaited()

    # Assert save_node output has correct URL format
    save_output = node_outputs["save_node"]
    assert save_output["comic_url"].startswith("/data/comics/")
    assert save_output["thumbnail_url"].startswith("/data/comics/")
    assert "_thumb" in save_output["thumbnail_url"]
    assert save_output["history_id"]  # non-empty


# ---------------------------------------------------------------------------
# Test 2: reference image -> uses image-to-image (generate)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_comic_graph_reference_image_uses_image_to_image(tmp_path):
    """When reference_image is provided, comic_node should call generate() (image-to-image)."""
    settings = _make_settings(tmp_path)
    graph = build_comic_graph()
    fake_image = _make_fake_image_data_uri()

    with patch("app.nodes.comic_node.ImageGenClient") as MockClient:
        instance = MockClient.return_value
        instance.generate = AsyncMock(return_value=fake_image)
        instance.generate_from_text = AsyncMock(return_value="should-not-be-used")

        inputs = _make_comic_inputs(reference_image="data:image/jpeg;base64,abc123")
        config = {"configurable": {"settings": settings}}

        node_outputs = await _collect_node_outputs(graph, inputs, config)

    # Assert generate (image-to-image) called once, generate_from_text NOT called
    instance.generate.assert_awaited_once()
    instance.generate_from_text.assert_not_awaited()

    # Assert save_node output has comic_url
    save_output = node_outputs["save_node"]
    assert save_output["comic_url"].startswith("/data/comics/")
    assert save_output["history_id"]


# ---------------------------------------------------------------------------
# Test 3: sensitive content flagged -> revise_node -> retry -> save
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_comic_graph_sensitive_retry_flow(tmp_path):
    """When comic_node gets sensitive content error, it triggers revise_node retry.

    Flow: prompt_node -> comic_node (sensitive) -> revise_node -> prompt_node -> comic_node (success) -> save_node
    """
    settings = _make_settings(tmp_path)
    graph = build_comic_graph()
    fake_image = _make_fake_image_data_uri()

    call_count = [0]
    original_gen_text = AsyncMock(return_value=fake_image)

    async def _generate_from_text_with_sensitive(*args, **kwargs):
        call_count[0] += 1
        if call_count[0] == 1:
            # First call: raise sensitive error
            from app.services.image_gen_client import ImageGenApiError
            raise ImageGenApiError("Content flagged as sensitive")
        # Second call: succeed
        return await original_gen_text(*args, **kwargs)

    # Mock revise_node's LLM call to return the same panels (simplified)
    revised_panels = [
        {"scene": f"Safe scene {i+1}", "dialogue": ""} for i in range(4)
    ]
    from app.services.llm_client import LLMResponse
    mock_llm_response = LLMResponse(
        content=json.dumps({"panels": revised_panels}),
        model="test",
        prompt_tokens=10,
        completion_tokens=20,
        total_tokens=30,
        finish_reason="stop",
    )

    with (
        patch("app.nodes.comic_node.ImageGenClient") as MockClient,
        patch("app.nodes.revise_node.LLMClient") as MockLLM,
    ):
        instance = MockClient.return_value
        instance.generate_from_text = _generate_from_text_with_sensitive
        instance.generate = AsyncMock(return_value="should-not-be-used")

        MockLLM.return_value.chat = AsyncMock(return_value=mock_llm_response)
        # extract_json_from_content is a static method on LLMClient, need to pass through
        MockLLM.extract_json_from_content = _RealLLMClient.extract_json_from_content

        inputs = _make_comic_inputs(reference_image="")
        config = {"configurable": {"settings": settings}}

        node_outputs = await _collect_node_outputs(graph, inputs, config)

    # Expected: prompt_node -> comic_node -> revise_node -> prompt_node -> comic_node -> save_node
    node_names = list(node_outputs.keys())
    assert node_names[0] == "prompt_node"
    assert node_names[1] == "comic_node"
    assert "revise_node" in node_names, f"Expected revise_node in flow, got: {node_names}"
    assert node_names[-1] == "save_node"

    # Verify final save output
    save_output = node_outputs["save_node"]
    assert save_output["comic_url"].startswith("/data/comics/")
    assert save_output["history_id"]
