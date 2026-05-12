"""GET /api/themes — return all available theme packs."""

from fastapi import APIRouter

from app.prompts.theme_packs import THEME_PACKS

router = APIRouter(prefix="/api", tags=["themes"])


@router.get("/themes")
async def list_themes() -> dict:
    """Return all theme packs with metadata (id, name, icon, color, etc.)."""
    return {"code": 0, "message": "success", "data": THEME_PACKS}
