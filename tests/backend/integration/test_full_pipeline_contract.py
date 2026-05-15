"""Full pipeline record-replay test — PipelineGraph end-to-end.

Mirrors the real user flow:
    OK gesture -> get_random_theme() -> PipelineGraph (script + comic) -> save

This is the ONLY record-replay test. Individual graph contract tests use manual mocks.
Uses RecordReplay to record real API responses or replay from fixtures.
"""

import base64
import os
from pathlib import Path

import pytest

from app.config import Settings
from app.graphs.pipeline_graph import build_pipeline_graph
from app.graphs.trace_collector import invoke_with_trace
from app.prompts.theme_packs import get_random_theme


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

# Sample photo for img2img — same as real exhibition flow
_SAMPLE_PHOTO = Path(__file__).resolve().parent.parent.parent.parent / "data" / "ccd6bcb3d0a579a2da643c7c49425bfb.jpg"


def _make_settings(tmp_path) -> Settings:
    """Create a Settings instance with all dirs needed for the full pipeline."""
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


def _load_reference_image() -> str:
    """Load sample photo as data URI for img2img."""
    img_b64 = base64.b64encode(_SAMPLE_PHOTO.read_bytes()).decode("utf-8")
    return f"data:image/jpeg;base64,{img_b64}"


# ---------------------------------------------------------------------------
# Record-replay test
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_full_pipeline_unified(tmp_path, record_mode, fixtures_dir):
    """End-to-end: mirrors the real exhibition flow.

    Flow: theme selection -> PipelineGraph (script + comic) -> save

    Recording (--record): calls real APIs, saves all responses to one fixture.
    Replay (default): loads fixture, replays API calls in order.

    Expected call order in fixture:
        1. LLM chat_stream (script_node) -> slang + panels (prompt includes theme world_setting)
        2. ImageGen generate (comic_node) -> comic image via img2img (prompt includes visual_style + reference photo)
    """
    from record_replay import RecordReplay

    settings = _make_settings(tmp_path)
    if record_mode:
        from dotenv import load_dotenv
        load_dotenv(override=True)
        from app.dependencies import get_cached_settings
        get_cached_settings.cache_clear()
        settings = Settings()

    fixture_path = fixtures_dir / "full_pipeline" / "happy_path.json"

    if not record_mode and not fixture_path.exists():
        pytest.skip("No fixture found. Run with --record to create.")

    # Pick a theme — same as the real router does
    theme = get_random_theme()

    # Reference image: real photo in record mode, placeholder in replay mode
    reference_image = _load_reference_image() if record_mode else "data:image/jpeg;base64,abc123"

    with RecordReplay(fixture_path, record_mode):
        # Single PipelineGraph call — replaces separate ScriptGraph + ComicGraph
        pipeline_graph = build_pipeline_graph()
        result, trace_id = await invoke_with_trace(
            pipeline_graph,
            {
                "trigger": "ok_gesture",
                "captured_image": reference_image,
                "reference_image": reference_image,
                "theme_id": theme["id"],
                "theme_name_zh": theme["name_zh"],
            },
            settings,
            flow_type="pipeline",
        )

    # --- Script assertions ---
    assert result["slang"]
    assert isinstance(result["slang"], str)
    assert result["origin"]
    assert isinstance(result["origin"], str)
    assert result["explanation"]
    assert isinstance(result["explanation"], str)
    assert isinstance(result["panel_count"], int)
    assert 3 <= result["panel_count"] <= 6
    assert isinstance(result["panels"], list)
    assert len(result["panels"]) == result["panel_count"]
    for panel in result["panels"]:
        assert "scene" in panel

    # --- Comic/save assertions ---
    assert result["comic_url"].startswith("/data/comics/")
    assert result["thumbnail_url"].startswith("/data/comics/")
    assert result["history_id"]
    assert "_thumb" in result["thumbnail_url"]
