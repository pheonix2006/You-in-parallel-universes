"""Opt-in live API smoke tests for LangGraph workflows.

These tests call real external APIs. They must never run unless
RUN_LIVE_API=1 is set explicitly.
"""

import os
import sys
from pathlib import Path

import pytest

_backend_dir = Path(__file__).resolve().parent.parent.parent.parent / "backend"
if str(_backend_dir) not in sys.path:
    sys.path.insert(0, str(_backend_dir))

from app.config import Settings

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        os.getenv("RUN_LIVE_API") != "1",
        reason="Set RUN_LIVE_API=1 to run real external API smoke tests",
    ),
]


def _has_script_key(settings: Settings) -> bool:
    return bool(settings.openai_api_key)


def _has_image_key(settings: Settings) -> bool:
    return bool(settings.qwen_image_apikey or settings.openrouter_image_apikey)


@pytest.fixture
def live_settings(tmp_path) -> Settings:
    os.environ["COMIC_STORAGE_DIR"] = str(tmp_path / "comics")
    os.environ["HISTORY_FILE"] = str(tmp_path / "history.json")
    os.environ["TRACE_DIR"] = str(tmp_path / "traces")
    os.environ["TRACE_ENABLED"] = "true"
    (tmp_path / "comics").mkdir(exist_ok=True)
    (tmp_path / "traces").mkdir(exist_ok=True)
    (tmp_path / "history.json").write_text("[]", encoding="utf-8")

    from app.dependencies import get_cached_settings
    get_cached_settings.cache_clear()
    yield Settings()
    get_cached_settings.cache_clear()


@pytest.mark.asyncio
async def test_live_script_graph_returns_valid_contract(live_settings):
    if not _has_script_key(live_settings):
        pytest.skip("Script API key is not configured")

    from app.graphs.script_graph import build_script_graph

    result = await build_script_graph().ainvoke(
        {"trigger": "ok_gesture"},
        config={"configurable": {"settings": live_settings}},
    )

    assert result["slang"]
    assert result["origin"]
    assert result["explanation"]
    assert 3 <= result["panel_count"] <= 6
    assert len(result["panels"]) == result["panel_count"]
    assert all(panel.get("scene") for panel in result["panels"])


@pytest.mark.asyncio
async def test_live_comic_graph_saves_image(live_settings):
    if not _has_image_key(live_settings):
        pytest.skip("Image generation API key is not configured")

    from pathlib import Path as LocalPath

    from app.graphs.comic_graph import build_comic_graph

    inputs = {
        "slang": "Break a leg",
        "origin": "Western theater",
        "explanation": "A phrase used to wish good luck before a performance.",
        "panel_count": 3,
        "panels": [
            {"scene": "A nervous actor waits backstage.", "dialogue": ""},
            {"scene": "A friend gives an encouraging gesture.", "dialogue": "Break a leg!"},
            {"scene": "The actor smiles under stage lights.", "dialogue": ""},
        ],
    }

    result = await build_comic_graph().ainvoke(
        inputs,
        config={"configurable": {"settings": live_settings}},
    )

    assert result["comic_url"].startswith("/data/comics/")
    assert result["thumbnail_url"].startswith("/data/comics/")
    assert result["history_id"]

    comic_path = LocalPath(live_settings.comic_storage_dir) / result["comic_url"].replace("/data/comics/", "")
    assert comic_path.exists()
