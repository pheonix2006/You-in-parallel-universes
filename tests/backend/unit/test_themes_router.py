"""Tests for GET /api/themes endpoint."""

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.fixture
def setup_env(tmp_path):
    """Minimal env setup for themes endpoint."""
    import os

    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "comics").mkdir()
    (data_dir / "traces").mkdir()
    (data_dir / "history.json").write_text("[]")
    os.environ["COMIC_STORAGE_DIR"] = str(data_dir / "comics")
    os.environ["HISTORY_FILE"] = str(data_dir / "history.json")
    os.environ["TRACE_DIR"] = str(data_dir / "traces")
    os.environ["TRACE_ENABLED"] = "false"
    os.environ["OPENAI_API_KEY"] = "test"
    os.environ["QWEN_IMAGE_APIKEY"] = "test"
    from app.dependencies import get_cached_settings

    get_cached_settings.cache_clear()
    yield data_dir
    for k in ["COMIC_STORAGE_DIR", "HISTORY_FILE", "TRACE_DIR", "TRACE_ENABLED"]:
        os.environ.pop(k, None)


@pytest.mark.asyncio
async def test_themes_endpoint_returns_all_themes(setup_env):
    """GET /api/themes should return all theme packs with required fields."""
    from app.main import create_app

    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        resp = await ac.get("/api/themes")

    assert resp.status_code == 200
    data = resp.json()
    assert data["code"] == 0
    assert len(data["data"]) == 17

    theme = data["data"][0]
    required_keys = {"id", "name_zh", "icon", "color"}
    assert required_keys.issubset(set(theme.keys()))


@pytest.mark.asyncio
async def test_themes_endpoint_theme_has_consistent_ids(setup_env):
    """GET /api/themes ids should match THEME_PACKS ids."""
    from app.main import create_app
    from app.prompts.theme_packs import THEME_PACKS

    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        resp = await ac.get("/api/themes")

    data = resp.json()
    response_ids = [t["id"] for t in data["data"]]
    expected_ids = [t["id"] for t in THEME_PACKS]
    assert response_ids == expected_ids
