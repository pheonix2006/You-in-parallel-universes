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


async def generate_for_theme(
    theme: ThemePack,
    settings: Settings,
    *,
    force: bool = False,
    custom_prompt: str | None = None,
) -> None:
    """为单个主题生成概念艺术图。"""
    import base64
    import io

    from PIL import Image

    theme_dir = ASSETS_DIR / theme["id"]
    concept_path = theme_dir / "concept.png"
    thumb_path = theme_dir / "concept_thumb.png"

    # 已存在且未强制覆盖则跳过
    if concept_path.exists() and not force:
        logger.info("跳过 %s（已存在，使用 --force 覆盖）", theme["id"])
        return

    # 构建 prompt
    prompt = custom_prompt or build_concept_prompt(theme)
    logger.info("正在为 %s (%s) 生成概念图...", theme["name_zh"], theme["id"])

    # 调用图片生成 API
    client = ImageGenClient(settings)
    image_base64 = await client.generate_from_text(prompt=prompt, size=CONCEPT_SIZE)

    # 解码并保存全尺寸图片
    image_data = base64.b64decode(image_base64.split(",", 1)[-1])
    img = Image.open(io.BytesIO(image_data))
    theme_dir.mkdir(parents=True, exist_ok=True)
    img.save(str(concept_path), "PNG")

    # 生成缩略图
    thumb_w = int(img.width * THUMB_SCALE)
    thumb_h = int(img.height * THUMB_SCALE)
    thumb = img.resize((thumb_w, thumb_h), Image.LANCZOS)
    thumb.save(str(thumb_path), "PNG")

    # 保存元数据
    save_meta(theme_dir, {
        "theme_id": theme["id"],
        "prompt": prompt,
        "provider": settings.image_gen_provider,
        "size": f"{img.width}x{img.height}",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "approved": False,
    })

    logger.info("已保存: %s (%dx%d)", concept_path, img.width, img.height)


def approve_theme(theme_id: str) -> None:
    """将主题素材标记为已审核通过。"""
    theme_dir = ASSETS_DIR / theme_id
    meta = load_meta(theme_dir)
    if meta is None:
        print(f"错误：主题 '{theme_id}' 的 meta.json 不存在。请先生成素材。")
        sys.exit(1)
    meta["approved"] = True
    save_meta(theme_dir, meta)
    print(f"已审核通过: {theme_id}")


def show_status() -> None:
    """打印所有主题素材的状态表。"""
    print(f"{'主题 ID':<20} {'状态':<12} {'已审核':<10} {'尺寸'}")
    print("-" * 60)
    for theme in THEME_PACKS:
        theme_dir = ASSETS_DIR / theme["id"]
        concept_path = theme_dir / "concept.png"
        meta = load_meta(theme_dir)

        if not concept_path.exists():
            status = "缺失"
            approved = "-"
            size = "-"
        else:
            status = "OK"
            approved = "是" if meta and meta.get("approved") else "否"
            size = meta.get("size", "?") if meta else "?"

        print(f"{theme['id']:<20} {status:<12} {approved:<10} {size}")


def main() -> None:
    """CLI 入口：主题概念艺术素材生成工具。"""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    parser = argparse.ArgumentParser(description="生成主题概念艺术素材")
    parser.add_argument("--all", action="store_true", help="为所有主题生成素材")
    parser.add_argument("--theme", type=str, help="为指定主题 ID 生成素材")
    parser.add_argument("--force", action="store_true", help="覆盖已有素材")
    parser.add_argument("--status", action="store_true", help="显示所有主题素材状态")
    parser.add_argument("--approve", type=str, metavar="THEME_ID", help="将指定主题标记为已审核")
    parser.add_argument("--prompt", type=str, help="自定义 prompt（需配合 --theme 使用）")

    args = parser.parse_args()

    if args.status:
        show_status()
        return

    if args.approve:
        approve_theme(args.approve)
        return

    if not args.all and not args.theme:
        parser.print_help()
        sys.exit(1)

    settings = get_settings()
    themes_to_gen = THEME_PACKS if args.all else [t for t in THEME_PACKS if t["id"] == args.theme]

    if not themes_to_gen:
        print(f"错误：未找到主题 '{args.theme}'。可用主题: {[t['id'] for t in THEME_PACKS]}")
        sys.exit(1)

    for theme in themes_to_gen:
        asyncio.run(generate_for_theme(
            theme, settings,
            force=args.force,
            custom_prompt=args.prompt,
        ))

    print(f"\n完成。使用 --status 查看，--approve <id> 标记为就绪。")


if __name__ == "__main__":
    main()
