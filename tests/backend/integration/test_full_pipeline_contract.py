"""Full pipeline record-replay test — ScriptGraph -> ComicGraph end-to-end.

Mirrors the real user flow:
    OK gesture -> get_random_theme() -> ScriptGraph (theme + blacklist)
    -> ComicGraph (theme visual_style + reference_image img2img)

This is the ONLY record-replay test. Individual graph contract tests use manual mocks.
Uses RecordReplay to record real API responses or replay from fixtures.
"""

import base64
import os
from pathlib import Path

import pytest

from app.config import Settings
from app.graphs.script_graph import build_script_graph
from app.graphs.comic_graph import build_comic_graph
from app.prompts.theme_packs import get_random_theme


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_BLACKLIST_SEED = ["画蛇添足", "守株待兔", "掩耳盗铃", "亡羊补牢", "刻舟求剑"]

# Sample photo for img2img — same as real exhibition flow
_SAMPLE_PHOTO = Path(__file__).resolve().parent.parent.parent.parent / "data" / "ccd6bcb3d0a579a2da643c7c49425bfb.jpg"


def _make_settings(tmp_path) -> Settings:
    """Create a Settings instance with all dirs needed for the full pipeline."""
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "comics").mkdir(exist_ok=True)
    (data_dir / "history.json").write_text("[]", encoding="utf-8")
    (data_dir / "traces").mkdir(exist_ok=True)
    blacklist_file = data_dir / "slang_blacklist.json"
    blacklist_file.write_text(
        '{"entries": ' + str(_BLACKLIST_SEED).replace("'", '"') + '}',
        encoding="utf-8",
    )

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
async def test_full_pipeline_script_then_comic(tmp_path, record_mode, fixtures_dir):
    """End-to-end: mirrors the real exhibition flow.

    Flow: theme selection -> ScriptGraph (LLM + blacklist) -> ComicGraph (img2img + visual_style)

    Recording (--record): calls real APIs, saves all responses to one fixture.
    Replay (default): loads fixture, replays API calls in order.

    Expected call order in fixture:
        1. LLM chat (script_node) -> slang + panels (prompt includes theme world_setting + blacklist)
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
        # Step 1: ScriptGraph — mirrors router/generate_script_endpoint
        script_graph = build_script_graph()
        script_result = await script_graph.ainvoke(
            {
                "trigger": "ok_gesture",
                "theme_id": theme["id"],
                "theme_name_zh": theme["name_zh"],
            },
            config={"configurable": {"settings": settings}},
        )

        # Step 2: ComicGraph — mirrors router/generate_comic_endpoint
        # reference_image = camera photo -> img2img mode (not text-to-image)
        comic_inputs = {
            "slang": script_result["slang"],
            "origin": script_result["origin"],
            "explanation": script_result["explanation"],
            "panel_count": script_result["panel_count"],
            "panels": script_result["panels"],
            "reference_image": reference_image,
            "theme_id": theme["id"],
            "theme_name_zh": theme["name_zh"],
        }
        comic_graph = build_comic_graph()
        comic_result = await comic_graph.ainvoke(
            comic_inputs,
            config={"configurable": {"settings": settings}},
        )

    # --- ScriptGraph assertions ---
    assert script_result["slang"]
    assert isinstance(script_result["slang"], str)
    assert script_result["slang"] not in _BLACKLIST_SEED, \
        f"Slang '{script_result['slang']}' should not duplicate blacklist entries"
    assert script_result["origin"]
    assert isinstance(script_result["origin"], str)
    assert script_result["explanation"]
    assert isinstance(script_result["explanation"], str)
    assert isinstance(script_result["panel_count"], int)
    assert 3 <= script_result["panel_count"] <= 6
    assert isinstance(script_result["panels"], list)
    assert len(script_result["panels"]) == script_result["panel_count"]
    for panel in script_result["panels"]:
        assert "scene" in panel

    # --- ComicGraph assertions ---
    assert comic_result["comic_url"].startswith("/data/comics/")
    assert comic_result["thumbnail_url"].startswith("/data/comics/")
    assert comic_result["history_id"]
    assert "_thumb" in comic_result["thumbnail_url"]
