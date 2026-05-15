"""集成测试：使用真实 API 为单个主题生成 slides。

此测试调用真实的 GLM LLM + Image Gen API，
验证完整 pipeline 端到端可用。

运行方式：
    cd backend && uv run pytest tests/backend/integration/test_slide_generation.py -v -s
"""

import sys
from pathlib import Path

# 将 backend/ 和 backend/scripts/ 加入路径
_BACKEND_DIR = Path(__file__).resolve().parent.parent.parent.parent / "backend"
sys.path.insert(0, str(_BACKEND_DIR / "scripts"))
sys.path.insert(0, str(_BACKEND_DIR))

import os

import pytest

from app.config import Settings
from app.prompts.theme_packs import THEME_PACKS
from generate_theme_assets import (
    SLIDE_COUNT,
    build_slide_user_prompt,
    generate_slide_images,
    generate_slides_text,
)


def _get_theme(theme_id: str):
    for t in THEME_PACKS:
        if t["id"] == theme_id:
            return t
    raise ValueError(f"Theme not found: {theme_id}")


def _has_api_keys() -> bool:
    """Check if required API keys are configured in .env."""
    try:
        s = Settings()
        return bool(s.openai_api_key and s.qwen_image_apikey)
    except Exception:
        return False


@pytest.fixture
def settings(tmp_path) -> Settings:
    """Load real Settings from .env with temp storage paths."""
    os.environ["COMIC_STORAGE_DIR"] = str(tmp_path / "comics")
    os.environ["HISTORY_FILE"] = str(tmp_path / "history.json")
    os.environ["TRACE_DIR"] = str(tmp_path / "traces")
    os.environ["TRACE_ENABLED"] = "false"
    return Settings()


@pytest.fixture
def test_theme():
    """使用 monster_hunter 作为测试主题（视觉效果明显）。"""
    return _get_theme("monster_hunter")


@pytest.fixture
def tmp_slides_dir(tmp_path, test_theme):
    """临时 slides 输出目录。"""
    return tmp_path / test_theme["id"] / "slides"


@pytest.fixture(autouse=True)
def skip_without_api_keys():
    """没有 API key 时自动跳过。"""
    if not _has_api_keys():
        pytest.skip("API keys not configured in .env — skipping integration test")


class TestSlideTextGeneration:
    """测试文案生成（LLM API）。"""

    @pytest.mark.asyncio
    async def test_generate_slides_text_real_api(self, test_theme, settings):
        """调用真实 LLM 生成 5 张 slide 文案。"""
        slides = await generate_slides_text(test_theme, settings)

        # 验证数量
        assert len(slides) == SLIDE_COUNT, f"期望 {SLIDE_COUNT} 张，实际 {len(slides)}"

        # 验证每张 slide 的字段完整性
        for slide in slides:
            assert slide["theme_id"] == test_theme["id"]
            assert slide["role"], f"slide {slide['index']} 缺少 role"
            assert slide["text"], f"slide {slide['index']} 缺少 text"
            assert slide["image_hint"], f"slide {slide['index']} 缺少 image_hint"
            assert slide["image_prompt"], f"slide {slide['index']} 缺少 image_prompt"
            assert len(slide["text"]) <= 100, (
                f"slide {slide['index']} text 过长: {slide['text']}"
            )
            assert len(slide["image_hint"]) >= 30, (
                f"slide {slide['index']} image_hint 过短"
            )

        # 验证叙事递进
        roles = [s["role"] for s in slides]
        assert "概览" in roles[0], f"第一张应该是世界概览，实际: {roles[0]}"
        assert "召唤" in roles[-1] or "冒险" in roles[-1], (
            f"最后一张应该是冒险召唤，实际: {roles[-1]}"
        )

        # 打印结果供人工审查
        print("\n=== 真实 API 生成的文案 ===")
        for slide in slides:
            print(f"\n[{slide['index']}] {slide['role']}")
            print(f"  text: {slide['text']}")
            hint_display = slide["image_hint"][:60]
            print(f"  image_hint: {hint_display}...")
            prompt_display = slide["image_prompt"][:80]
            print(f"  image_prompt: {prompt_display}...")


class TestSlideUserPrompt:
    """测试 prompt 构建函数（不调用 API，纯本地验证）。"""

    def test_build_slide_user_prompt_contains_theme_info(self, test_theme):
        """验证 user prompt 包含主题关键信息。"""
        prompt = build_slide_user_prompt(test_theme)

        assert test_theme["name_zh"] in prompt
        assert test_theme["world_setting"] in prompt
        assert test_theme["visual_style"] in prompt
        assert str(SLIDE_COUNT) in prompt

        print(f"\n=== 构建的 user prompt ===\n{prompt}")


class TestSlideImageGeneration:
    """测试图片生成（Image Gen API）。"""

    @pytest.mark.asyncio
    async def test_generate_single_slide_image(self, test_theme, settings, tmp_slides_dir):
        """调用真实 Image Gen API 生成单张 slide 图片。"""
        # 先生成文案
        slides = await generate_slides_text(test_theme, settings)
        single_slide = [slides[0]]  # 只测第一张，节省 API 费用

        await generate_slide_images(single_slide, tmp_slides_dir, settings)

        # 验证图片文件
        img_path = tmp_slides_dir / "slide_1.png"
        assert img_path.exists(), "slide_1.png 未生成"

        from PIL import Image

        img = Image.open(str(img_path))
        print(f"\n生成图片尺寸: {img.width}x{img.height}")
        assert img.width > 0
        assert img.height > 0

        # 打印图片信息
        file_size_kb = img_path.stat().st_size / 1024
        print(f"文件大小: {file_size_kb:.1f} KB")
        assert file_size_kb > 10, f"图片文件过小，可能无效: {file_size_kb:.1f} KB"
