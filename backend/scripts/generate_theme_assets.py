"""CLI 脚本：预生成主题概念艺术素材。"""

from __future__ import annotations

import sys
from pathlib import Path

# 确保 backend/ 在 sys.path 上，使 `app.*` 导入生效
_BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

import argparse
import asyncio
import json
import logging
from datetime import datetime

from app.config import Settings, get_settings
from app.prompts.theme_packs import THEME_PACKS, ThemePack
from app.services.image_gen_client import ImageGenClient

logger = logging.getLogger(__name__)

ASSETS_DIR = _BACKEND_DIR / "assets" / "themes"
CONCEPT_SIZE = "2688*1536"
THUMB_SCALE = 0.25  # 672x384


def build_concept_prompt(theme: ThemePack) -> str:
    """从主题包定义构建概念图 prompt。"""
    return (
        f"Cinematic concept art, {theme['visual_style']}. "
        f"Scene: {theme['world_setting']} "
        f"16:9 landscape, no text, no characters, pure environment atmosphere shot. "
        f"High detail, professional digital art."
    )


def save_meta(theme_dir: Path, meta: dict) -> None:
    """将 meta.json 写入主题素材目录。"""
    theme_dir.mkdir(parents=True, exist_ok=True)
    meta_path = theme_dir / "meta.json"
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")


def load_meta(theme_dir: Path) -> dict | None:
    """从主题素材目录读取 meta.json。目录不存在时返回 None。"""
    meta_path = theme_dir / "meta.json"
    if not meta_path.exists():
        return None
    return json.loads(meta_path.read_text(encoding="utf-8"))
