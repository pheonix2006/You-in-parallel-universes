"""ComicGraph contract tests -- compiled graph happy path + reference image.

Tests the compiled ComicGraph pipeline:
    START -> prompt_node -> [condense_node] -> comic_node -> save_node -> END

Uses mocked ImageGenClient to validate contract invariants without real API calls.
"""

import base64
import os

import pytest
from io import BytesIO
from unittest.mock import AsyncMock, patch, MagicMock

from PIL import Image

from app.config import Settings
from app.graphs.comic_graph import build_comic_graph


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
    blacklist_file = data_dir / "slang_blacklist.json"
    blacklist_file.write_text('{"entries": []}', encoding="utf-8")

    env_vars = {
        "SLANG_BLACKLIST_FILE": str(blacklist_file),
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
# Test 1: short prompt -> prompt_node -> comic_node -> save_node
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_comic_graph_short_prompt_runs_prompt_comic_save(tmp_path):
    """Short prompt should route directly to comic_node (skip condense_node).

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
# Test 3: long prompt -> condense_node (LLM fails -> hard truncation fallback)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_comic_graph_condenses_when_prompt_exceeds_token_limit(tmp_path):
    """Prompt exceeding token limit triggers condense_node.

    LLM condense fails (forced), so hard-truncation fallback kicks in.
    Expected node order: prompt_node -> condense_node -> comic_node -> save_node
    """
    import app.graphs.comic_graph as comic_graph_module

    settings = _make_settings(tmp_path)
    graph = build_comic_graph()
    fake_image = _make_fake_image_data_uri()

    with (
        patch.object(comic_graph_module, "count_tokens", return_value=9999),
        patch("app.nodes.condense_node.LLMClient") as MockLLM,
        patch("app.nodes.comic_node.ImageGenClient") as MockImageGen,
    ):
        # Force LLM condense to fail -> fallback to hard truncation
        MockLLM.return_value.chat = AsyncMock(side_effect=Exception("LLM down"))

        instance = MockImageGen.return_value
        instance.generate_from_text = AsyncMock(return_value=fake_image)
        instance.generate = AsyncMock(return_value="should-not-be-used")

        inputs = _make_comic_inputs(reference_image="")
        config = {"configurable": {"settings": settings}}

        node_outputs = await _collect_node_outputs(graph, inputs, config)

    # Assert node execution order
    assert list(node_outputs.keys()) == [
        "prompt_node", "condense_node", "comic_node", "save_node",
    ]

    # Assert condense_node produced a (truncated) comic_prompt
    condense_output = node_outputs["condense_node"]
    assert "comic_prompt" in condense_output
    assert isinstance(condense_output["comic_prompt"], str)
    assert len(condense_output["comic_prompt"]) > 0

    # Assert save_node output has history_id
    save_output = node_outputs["save_node"]
    assert save_output["history_id"]

    # Assert generate_from_text called once (text-only, no reference image)
    instance.generate_from_text.assert_awaited_once()
    instance.generate.assert_not_awaited()


# ---------------------------------------------------------------------------
# Test 4: prompt_node returns errors -> routes to END
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_comic_graph_stops_after_prompt_errors(tmp_path):
    """If prompt_node returns errors, _route_on_token_limit routes to END.

    ImageGenClient should NOT be called.
    Expected node order: ["prompt_node"]
    """
    import app.graphs.comic_graph as comic_graph_module

    settings = _make_settings(tmp_path)

    async def fake_prompt(state, config):
        return {"errors": ["prompt failed"]}

    with (
        patch.object(comic_graph_module, "prompt_node", fake_prompt),
        patch("app.nodes.comic_node.ImageGenClient") as MockImageGen,
    ):
        # Build graph INSIDE the patch so it picks up the patched prompt_node
        graph = build_comic_graph()

        instance = MockImageGen.return_value
        instance.generate_from_text = AsyncMock(return_value="should-not-be-used")
        instance.generate = AsyncMock(return_value="should-not-be-used")

        inputs = _make_comic_inputs(reference_image="")
        config = {"configurable": {"settings": settings}}

        node_outputs = await _collect_node_outputs(graph, inputs, config)

    # Assert only prompt_node ran
    assert list(node_outputs.keys()) == ["prompt_node"]

    # Assert errors propagated
    assert node_outputs["prompt_node"]["errors"] == ["prompt failed"]

    # Assert ImageGenClient was NOT instantiated / called
    MockImageGen.assert_not_called()


# ---------------------------------------------------------------------------
# Test 5: condense_node returns errors -> routes to END
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_comic_graph_stops_after_condense_errors(tmp_path):
    """If condense_node returns errors, _route_after_condense routes to END.

    ImageGenClient should NOT be called.
    Expected node order: ["prompt_node", "condense_node"]
    """
    import app.graphs.comic_graph as comic_graph_module

    settings = _make_settings(tmp_path)

    async def fake_prompt_no_error(state, config):
        """Return a valid comic_prompt so routing proceeds to condense check."""
        from app.prompts.comic_prompt import build_comic_prompt
        comic_prompt = build_comic_prompt(
            slang=state["slang"],
            origin=state["origin"],
            explanation=state["explanation"],
            panels=state["panels"],
        )
        return {"comic_prompt": comic_prompt}

    async def fake_condense_error(state, config):
        return {"errors": ["condense failed"]}

    with (
        patch.object(comic_graph_module, "prompt_node", fake_prompt_no_error),
        patch.object(comic_graph_module, "count_tokens", return_value=9999),
        patch.object(comic_graph_module, "condense_node", fake_condense_error),
        patch("app.nodes.comic_node.ImageGenClient") as MockImageGen,
    ):
        # Build graph INSIDE the patch so it picks up the patched functions
        graph = build_comic_graph()

        instance = MockImageGen.return_value
        instance.generate_from_text = AsyncMock(return_value="should-not-be-used")
        instance.generate = AsyncMock(return_value="should-not-be-used")

        inputs = _make_comic_inputs(reference_image="")
        config = {"configurable": {"settings": settings}}

        node_outputs = await _collect_node_outputs(graph, inputs, config)

    # Assert node execution order
    assert list(node_outputs.keys()) == ["prompt_node", "condense_node"]

    # Assert errors propagated from condense_node
    assert node_outputs["condense_node"]["errors"] == ["condense failed"]

    # Assert ImageGenClient was NOT called
    MockImageGen.assert_not_called()
