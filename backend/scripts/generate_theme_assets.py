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
from app.services.llm_client import LLMClient

logger = logging.getLogger(__name__)

ASSETS_DIR = _BACKEND_DIR / "assets" / "themes"
CONCEPT_SIZE = "2688*1536"
THUMB_SCALE = 0.25  # 672x384

SLIDE_SIZE = "1536*1024"  # 3:2 landscape
SLIDE_COUNT = 5

SLIDE_SYSTEM_PROMPT = """\
你是一位世界观叙事设计师，同时精通电影概念艺术的画面指导。

你的任务是根据给定的主题设定，为一组展示卡片撰写配文和画面描述。
这些卡片会在用户等待漫画生成时按序播放，构成一个"走进故事世界"的沉浸式体验。

## 叙事结构（5 张卡片按顺序播放）

1. 世界概览：像电影开场的第一幕，用一个镜头让用户感受到这个世界的独特魅力
2. 标志性场景：聚焦这个世界最具代表性的一个场景或元素，展现最精彩的一面
3. 氛围细节：用感官细节让用户身临其境，调动视觉、听觉、触觉的想象
4. 角色暗示：用第二人称"你"暗示用户即将在这个世界中扮演的角色，拉近距离
5. 冒险召唤：留一个悬念，预告即将展开的故事，让用户期待漫画

## 文案规则

- text：中文，不超过 80 字，2-3 句话，有画面感和文学性
- 5 条 text 连起来读要有递进感：远观 → 走近 → 感受 → 身份 → 出发
- 风格要匹配主题气质，科幻就冷峻，童话就温暖，武侠就古意，不要千篇一律
- 不要使用感叹号

## 画面描述规则

- image_hint：中文，80-120 字，写给概念艺术画师的画面 brief
- 必须包含：构图方式（俯视/仰视/平视/特写等）、主体内容、光影方向、色调倾向、氛围关键词
- 不允许出现文字、招牌、书籍等需要阅读的元素
- 人物只允许以剪影、背影、侧影等暗示形式出现，不允许出现清晰面容
- image_hint 要和 text 形成呼应，文字传达的情绪在画面中能直观感受到

## 输出格式

严格输出以下 JSON 数组，不要输出任何其他内容：
[
  {
    "role": "世界概览",
    "text": "...",
    "image_hint": "..."
  },
  {
    "role": "标志性场景",
    "text": "...",
    "image_hint": "..."
  },
  {
    "role": "氛围细节",
    "text": "...",
    "image_hint": "..."
  },
  {
    "role": "角色暗示",
    "text": "...",
    "image_hint": "..."
  },
  {
    "role": "冒险召唤",
    "text": "...",
    "image_hint": "..."
  }
]\
"""


def build_concept_prompt(theme: ThemePack) -> str:
    """从主题包定义构建概念图 prompt。"""
    return (
        f"Cinematic concept art, {theme['visual_style']}. "
        f"Scene: {theme['world_setting']} "
        f"16:9 landscape, no text, no characters, pure environment atmosphere shot. "
        f"High detail, professional digital art."
    )


def build_slide_user_prompt(theme: ThemePack) -> str:
    """构建 slide 文案生成的 user prompt。"""
    return (
        f"请为以下主题生成 {SLIDE_COUNT} 张展示卡片的文案和画面描述。\n\n"
        f"主题名称：{theme['name_zh']}（{theme['name_en']}）\n"
        f"世界观设定：{theme['world_setting']}\n"
        f"视觉风格：{theme['visual_style']}"
    )


def build_slide_image_prompt(
    image_hint: str, visual_style: str, world_setting: str
) -> str:
    """拼接 slide 图片生成的完整 prompt。"""
    return (
        f"{image_hint}。{visual_style}。"
        f"场景背景：{world_setting}。"
        f"3:2 构图，无文字，无清晰人物面部，电影级概念艺术。"
    )


def parse_slides_json(content: str) -> list[dict]:
    """从 LLM 响应中提取 slides JSON 数组。"""
    import re as _re

    text = content.strip()

    # 策略 1: 直接解析
    try:
        result = json.loads(text)
        if isinstance(result, list):
            return result
    except json.JSONDecodeError:
        pass

    # 策略 2: 从 ```json ... ``` 提取
    md_match = _re.search(r"```(?:json)?\s*\n?(.*?)```", text, _re.DOTALL)
    if md_match:
        try:
            result = json.loads(md_match.group(1).strip())
            if isinstance(result, list):
                return result
        except json.JSONDecodeError:
            pass

    # 策略 3: 提取第一个 [...] 块，容忍尾部逗号
    bracket_match = _re.search(r"\[.*\]", text, _re.DOTALL)
    if bracket_match:
        cleaned = _re.sub(r",\s*([}\]])", r"\1", bracket_match.group(0))
        try:
            result = json.loads(cleaned)
            if isinstance(result, list):
                return result
        except json.JSONDecodeError:
            pass

    raise ValueError(
        f"无法从 LLM 响应中提取 slides 数组 (len={len(content)}): {content[:500]}"
    )


def save_slide_json(slides_dir: Path, index: int, slide_data: dict) -> None:
    """将单张 slide 的 JSON 写入 slides 目录。"""
    slides_dir.mkdir(parents=True, exist_ok=True)
    path = slides_dir / f"slide_{index}.json"
    path.write_text(json.dumps(slide_data, indent=2, ensure_ascii=False), encoding="utf-8")


def load_slide_json(slides_dir: Path, index: int) -> dict | None:
    """读取单张 slide 的 JSON，不存在时返回 None。"""
    path = slides_dir / f"slide_{index}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


async def generate_slides_text(theme: ThemePack, settings: Settings) -> list[dict]:
    """调用 LLM 生成 5 张 slide 的文案，返回带 image_prompt 的完整数据列表。"""
    client = LLMClient(settings)
    response = await client.chat(
        system_prompt=SLIDE_SYSTEM_PROMPT,
        user_text=build_slide_user_prompt(theme),
        temperature=0.8,
    )
    raw_slides = parse_slides_json(response.content)

    if len(raw_slides) != SLIDE_COUNT:
        logger.warning(
            "期望 %d 张 slide，实际得到 %d 张，将截断或补齐",
            SLIDE_COUNT, len(raw_slides),
        )
        raw_slides = raw_slides[:SLIDE_COUNT]

    result: list[dict] = []
    for i, slide in enumerate(raw_slides, 1):
        image_prompt = build_slide_image_prompt(
            image_hint=slide.get("image_hint", ""),
            visual_style=theme["visual_style"],
            world_setting=theme["world_setting"],
        )
        result.append({
            "theme_id": theme["id"],
            "index": i,
            "role": slide.get("role", ""),
            "text": slide.get("text", ""),
            "image_hint": slide.get("image_hint", ""),
            "image_prompt": image_prompt,
            "provider": settings.image_gen_provider,
            "size": SLIDE_SIZE.replace("*", "x"),
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "approved": False,
        })
    return result


async def generate_slide_images(
    slides_data: list[dict],
    slides_dir: Path,
    settings: Settings,
) -> None:
    """根据 slides_data 中的 image_prompt 生成图片。"""
    import base64
    import io

    from PIL import Image

    client = ImageGenClient(settings)
    slides_dir.mkdir(parents=True, exist_ok=True)

    for slide in slides_data:
        idx = slide["index"]
        img_path = slides_dir / f"slide_{idx}.png"

        if img_path.exists():
            logger.info("跳过 slide %d 图片（已存在）", idx)
            continue

        logger.info("正在生成 slide %d 图片...", idx)
        image_base64 = await client.generate_from_text(
            prompt=slide["image_prompt"],
            size=SLIDE_SIZE,
        )

        image_data = base64.b64decode(image_base64.split(",", 1)[-1])
        img = Image.open(io.BytesIO(image_data))
        img.save(str(img_path), "PNG")
        logger.info("已保存: %s (%dx%d)", img_path, img.width, img.height)


async def generate_slides_for_theme(
    theme: ThemePack,
    settings: Settings,
    *,
    force: bool = False,
    text_only: bool = False,
    image_only: bool = False,
) -> None:
    """为单个主题生成完整的 slides（文案 + 图片）。"""
    slides_dir = ASSETS_DIR / theme["id"] / "slides"

    existing_json = load_slide_json(slides_dir, 1)
    if existing_json and not force and not text_only and not image_only:
        logger.info("跳过 %s slides（已存在，使用 --force 覆盖）", theme["id"])
        return

    slides_data: list[dict] = []

    if not image_only:
        logger.info("正在为 %s 生成 slide 文案...", theme["name_zh"])
        slides_data = await generate_slides_text(theme, settings)
        for slide in slides_data:
            save_slide_json(slides_dir, slide["index"], slide)
        logger.info("已保存 %d 张 slide 文案", len(slides_data))
    else:
        for i in range(1, SLIDE_COUNT + 1):
            data = load_slide_json(slides_dir, i)
            if data:
                slides_data.append(data)
        if not slides_data:
            logger.error("没有找到已有文案，请先运行 --slides 生成文案")
            return

    if not text_only:
        await generate_slide_images(slides_data, slides_dir, settings)

    logger.info("主题 %s slides 生成完成", theme["id"])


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


def approve_slide(theme_id: str, index: int, *, assets_dir: Path | None = None) -> None:
    """审核通过某张 slide。"""
    base = assets_dir or ASSETS_DIR
    slides_dir = base / theme_id / "slides"
    data = load_slide_json(slides_dir, index)
    if data is None:
        print(f"错误：slide_{index}.json 不存在于主题 '{theme_id}'。")
        sys.exit(1)
    data["approved"] = True
    save_slide_json(slides_dir, index, data)
    print(f"已审核通过: {theme_id} slide_{index}")


def approve_slides(theme_id: str, *, assets_dir: Path | None = None) -> None:
    """审核通过某主题的所有 slides。"""
    base = assets_dir or ASSETS_DIR
    slides_dir = base / theme_id / "slides"
    for i in range(1, SLIDE_COUNT + 1):
        data = load_slide_json(slides_dir, i)
        if data:
            data["approved"] = True
            save_slide_json(slides_dir, i, data)
    print(f"已审核通过: {theme_id} 所有 slides")


def show_status() -> None:
    """打印所有主题素材的状态表（含 slides）。"""
    print(f"{'主题 ID':<20} {'概念图':<10} {'已审核':<8} {'Slides':<10}")
    print("-" * 55)
    for theme in THEME_PACKS:
        theme_dir = ASSETS_DIR / theme["id"]
        concept_path = theme_dir / "concept.png"
        meta = load_meta(theme_dir)

        concept_status = "OK" if concept_path.exists() else "缺失"
        approved = "是" if meta and meta.get("approved") else "否"

        slides_dir = theme_dir / "slides"
        slide_count = 0
        approved_count = 0
        for i in range(1, SLIDE_COUNT + 1):
            sd = load_slide_json(slides_dir, i)
            if sd:
                slide_count += 1
                if sd.get("approved"):
                    approved_count += 1

        slide_status = f"{slide_count}/{SLIDE_COUNT}"
        if slide_count > 0:
            slide_status += f" ({approved_count}审核通过)"

        print(f"{theme['id']:<20} {concept_status:<10} {approved:<8} {slide_status}")


def main() -> None:
    """CLI 入口：主题概念艺术素材生成工具。"""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    parser = argparse.ArgumentParser(description="生成主题概念艺术素材")
    parser.add_argument("--all", action="store_true", help="为所有主题生成素材")
    parser.add_argument("--theme", type=str, help="为指定主题 ID 生成素材")
    parser.add_argument("--force", action="store_true", help="覆盖已有素材")
    parser.add_argument("--status", action="store_true", help="显示所有主题素材状态")
    parser.add_argument("--approve", type=str, metavar="THEME_ID", help="将指定主题概念图标记为已审核")
    parser.add_argument("--prompt", type=str, help="自定义 prompt（需配合 --theme 使用）")

    # Slides 相关
    parser.add_argument("--slides", action="store_true", help="生成 slides（文案+图片）而非概念图")
    parser.add_argument("--text-only", action="store_true", help="仅重新生成文案（需配合 --slides）")
    parser.add_argument("--image-only", action="store_true", help="仅重新生成图片（需配合 --slides）")
    parser.add_argument("--approve-slide", type=str, nargs=2, metavar=("THEME_ID", "INDEX"),
                        help="审核通过指定 slide")
    parser.add_argument("--approve-slides", type=str, metavar="THEME_ID",
                        help="审核通过指定主题所有 slides")

    args = parser.parse_args()

    if args.status:
        show_status()
        return

    if args.approve:
        approve_theme(args.approve)
        return

    if args.approve_slide:
        approve_slide(args.approve_slide[0], int(args.approve_slide[1]))
        return

    if args.approve_slides:
        approve_slides(args.approve_slides)
        return

    if not args.all and not args.theme:
        parser.print_help()
        sys.exit(1)

    settings = get_settings()
    themes_to_gen = THEME_PACKS if args.all else [t for t in THEME_PACKS if t["id"] == args.theme]

    if not themes_to_gen:
        print(f"错误：未找到主题 '{args.theme}'。可用主题: {[t['id'] for t in THEME_PACKS]}")
        sys.exit(1)

    if args.slides:
        for theme in themes_to_gen:
            asyncio.run(generate_slides_for_theme(
                theme, settings,
                force=args.force,
                text_only=args.text_only,
                image_only=args.image_only,
            ))
        print(f"\n完成。使用 --status 查看，--approve-slides <id> 标记为就绪。")
    else:
        for theme in themes_to_gen:
            asyncio.run(generate_for_theme(
                theme, settings,
                force=args.force,
                custom_prompt=args.prompt,
            ))
        print(f"\n完成。使用 --status 查看，--approve <id> 标记为就绪。")


if __name__ == "__main__":
    main()
