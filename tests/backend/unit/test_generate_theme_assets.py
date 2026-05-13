"""主题素材生成脚本的单元测试。"""
import json
import sys
from pathlib import Path

# 将 scripts 目录加入路径以便导入
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent / "backend" / "scripts"))

from generate_theme_assets import build_concept_prompt, load_meta, save_meta
from app.prompts.theme_packs import THEME_PACKS


def _get_theme(theme_id: str):
    for t in THEME_PACKS:
        if t["id"] == theme_id:
            return t
    raise ValueError(f"Theme not found: {theme_id}")


def test_build_concept_prompt_cyberpunk():
    """测试赛博朋克主题的 prompt 生成。"""
    theme = _get_theme("cyberpunk")
    prompt = build_concept_prompt(theme)

    assert "Cinematic concept art" in prompt
    assert "Neon cyan and magenta" in prompt  # from visual_style
    assert "2087 neon-lit megacity" in prompt  # from world_setting
    assert "no text" in prompt
    assert "no characters" in prompt


def test_build_concept_prompt_all_themes():
    """所有主题都应产出非空 prompt。"""
    for theme in THEME_PACKS:
        prompt = build_concept_prompt(theme)
        assert len(prompt) > 50, f"Prompt too short for {theme['id']}: {prompt}"
        assert theme["visual_style"][:20] in prompt


def test_save_and_load_meta(tmp_path: Path):
    """测试 meta.json 的读写。"""
    theme_dir = tmp_path / "cyberpunk"
    theme_dir.mkdir()

    meta = {
        "theme_id": "cyberpunk",
        "prompt": "Cinematic concept art, neon lights...",
        "provider": "dashscope",
        "size": "2688x1536",
        "created_at": "2026-05-13T10:30:00",
        "approved": False,
    }

    save_meta(theme_dir, meta)
    loaded = load_meta(theme_dir)

    assert loaded == meta


def test_load_meta_missing_dir(tmp_path: Path):
    """不存在的目录应返回 None。"""
    missing = tmp_path / "nonexistent"
    result = load_meta(missing)
    assert result is None


# ── Slide 相关测试 ──

from generate_theme_assets import (
    build_slide_user_prompt,
    build_slide_image_prompt,
    parse_slides_json,
    SLIDE_SYSTEM_PROMPT,
    SLIDE_COUNT,
    SLIDE_SIZE,
)


def test_build_slide_user_prompt_cyberpunk():
    """测试 slide user prompt 生成。"""
    theme = _get_theme("cyberpunk")
    prompt = build_slide_user_prompt(theme)

    assert "赛博朋克" in prompt
    assert "Cyberpunk" in prompt
    assert "2087" in prompt or "neon" in prompt.lower()


def test_build_slide_user_prompt_all_themes():
    """所有主题应产出非空 user prompt。"""
    for theme in THEME_PACKS:
        prompt = build_slide_user_prompt(theme)
        assert len(prompt) > 20, f"User prompt too short for {theme['id']}"
        assert theme["name_zh"] in prompt


def test_build_slide_image_prompt():
    """测试图片 prompt 拼接。"""
    prompt = build_slide_image_prompt(
        image_hint="俯瞰一座被雨水浸润的未来都市",
        visual_style="霓虹青蓝与品红交织",
        world_setting="2087年的霓虹之城",
    )

    assert "俯瞰一座被雨水浸润的未来都市" in prompt
    assert "霓虹青蓝与品红交织" in prompt
    assert "2087年的霓虹之城" in prompt
    assert "3:2" in prompt
    assert "无文字" in prompt


def test_parse_slides_json_valid_array():
    """测试合法 JSON 数组解析。"""
    content = '```json\n[\n  {"role": "世界概览", "text": "测试", "image_hint": "测试图"}\n]\n```'
    result = parse_slides_json(content)
    assert len(result) == 1
    assert result[0]["role"] == "世界概览"


def test_parse_slides_json_plain():
    """测试纯 JSON 数组（无 markdown 包裹）。"""
    content = '[{"role": "世界概览", "text": "测试", "image_hint": "测试图"}]'
    result = parse_slides_json(content)
    assert len(result) == 1


def test_parse_slides_json_trailing_comma():
    """测试容忍尾部逗号。"""
    content = '[{"role": "世界概览", "text": "测试", "image_hint": "测试图"},]'
    result = parse_slides_json(content)
    assert len(result) == 1


def test_parse_slides_json_invalid():
    """测试非法输入抛出 ValueError。"""
    import pytest
    with pytest.raises(ValueError, match="无法从 LLM 响应中提取"):
        parse_slides_json("这不是 JSON")


def test_slide_constants():
    """测试 slide 常量值。"""
    assert SLIDE_COUNT == 5
    assert SLIDE_SIZE == "1536*1024"
    assert len(SLIDE_SYSTEM_PROMPT) > 100


# ── Slide I/O + 文案生成测试 ──

from generate_theme_assets import save_slide_json, load_slide_json


def test_save_and_load_slide_json(tmp_path: Path):
    """测试 slide JSON 的读写。"""
    slides_dir = tmp_path / "cyberpunk" / "slides"
    slide_data = {
        "theme_id": "cyberpunk",
        "index": 1,
        "role": "世界概览",
        "text": "雨落霓虹城，光影永不眠。",
        "image_hint": "俯瞰未来都市...",
        "image_prompt": "俯瞰未来都市。霓虹青蓝...3:2 构图。",
        "provider": "dashscope",
        "size": "1536x1024",
        "created_at": "2026-05-13T10:30:00",
        "approved": False,
    }

    save_slide_json(slides_dir, 1, slide_data)
    loaded = load_slide_json(slides_dir, 1)

    assert loaded == slide_data


def test_load_slide_json_missing(tmp_path: Path):
    """不存在的 slide 返回 None。"""
    slides_dir = tmp_path / "missing" / "slides"
    result = load_slide_json(slides_dir, 1)
    assert result is None


def test_generate_slides_text_mocked(tmp_path: Path, monkeypatch):
    """测试文案生成函数（mock LLM）。"""
    import asyncio
    from unittest.mock import AsyncMock

    from generate_theme_assets import generate_slides_text

    mock_response = type("LLMResponse", (), {
        "content": json.dumps([
            {"role": "世界概览", "text": "测试文案1", "image_hint": "测试画面1"},
            {"role": "标志性场景", "text": "测试文案2", "image_hint": "测试画面2"},
            {"role": "氛围细节", "text": "测试文案3", "image_hint": "测试画面3"},
            {"role": "角色暗示", "text": "测试文案4", "image_hint": "测试画面4"},
            {"role": "冒险召唤", "text": "测试文案5", "image_hint": "测试画面5"},
        ], ensure_ascii=False),
        "model": "test-model",
    })()

    monkeypatch.setattr(
        "generate_theme_assets.LLMClient",
        lambda settings: type("MockClient", (), {"chat": AsyncMock(return_value=mock_response)})(),
    )

    theme = _get_theme("cyberpunk")
    from app.config import Settings
    settings = Settings()
    result = asyncio.run(generate_slides_text(theme, settings))

    assert len(result) == 5
    assert result[0]["role"] == "世界概览"
    assert result[0]["image_prompt"]  # 应已拼接
    assert result[0]["theme_id"] == "cyberpunk"
    assert result[0]["index"] == 1


# ── 图片生成 + 完整 Pipeline + 审核测试 ──

from generate_theme_assets import (
    generate_slide_images,
    generate_slides_for_theme,
    approve_slide,
    approve_slides,
)


def test_generate_slide_images_mocked(tmp_path, monkeypatch):
    """测试图片生成函数（mock ImageGenClient）。"""
    import asyncio
    from unittest.mock import AsyncMock
    import base64
    from PIL import Image
    import io

    img = Image.new("RGBA", (1, 1))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    fake_b64 = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()

    mock_client = type("MockClient", (), {
        "generate_from_text": AsyncMock(return_value=fake_b64),
    })()
    monkeypatch.setattr(
        "generate_theme_assets.ImageGenClient",
        lambda settings: mock_client,
    )

    slides_data = [
        {
            "theme_id": "test",
            "index": 1,
            "role": "世界概览",
            "text": "测试",
            "image_hint": "测试图",
            "image_prompt": "测试 prompt",
            "provider": "dashscope",
            "size": "1536x1024",
            "created_at": "2026-05-13T10:00:00",
            "approved": False,
        },
    ]

    slides_dir = tmp_path / "test" / "slides"
    from app.config import Settings
    settings = Settings()

    asyncio.run(generate_slide_images(slides_data, slides_dir, settings))

    assert (slides_dir / "slide_1.png").exists()
    assert mock_client.generate_from_text.call_count == 1


def test_generate_slides_for_theme_mocked(tmp_path, monkeypatch):
    """测试完整 pipeline（mock LLM + ImageGen）。"""
    import asyncio
    from unittest.mock import AsyncMock
    import base64
    from PIL import Image
    import io

    slides_json = [
        {"role": f"角色{i}", "text": f"文案{i}", "image_hint": f"画面{i}"}
        for i in range(5)
    ]
    mock_llm_response = type("LLMResponse", (), {
        "content": json.dumps(slides_json, ensure_ascii=False),
        "model": "test",
    })()
    monkeypatch.setattr(
        "generate_theme_assets.LLMClient",
        lambda s: type("C", (), {"chat": AsyncMock(return_value=mock_llm_response)})(),
    )

    img = Image.new("RGBA", (10, 10))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    fake_b64 = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    monkeypatch.setattr(
        "generate_theme_assets.ImageGenClient",
        lambda s: type("C", (), {"generate_from_text": AsyncMock(return_value=fake_b64)})(),
    )

    monkeypatch.setattr("generate_theme_assets.ASSETS_DIR", tmp_path)

    theme = _get_theme("cyberpunk")
    from app.config import Settings
    settings = Settings()

    asyncio.run(generate_slides_for_theme(theme, settings, force=True))

    slides_dir = tmp_path / "cyberpunk" / "slides"
    for i in range(1, 6):
        assert (slides_dir / f"slide_{i}.json").exists(), f"slide_{i}.json missing"
        assert (slides_dir / f"slide_{i}.png").exists(), f"slide_{i}.png missing"


def test_approve_slide(tmp_path):
    """测试审核单张 slide。"""
    slides_dir = tmp_path / "cyberpunk" / "slides"
    save_slide_json(slides_dir, 1, {
        "theme_id": "cyberpunk", "index": 1, "role": "世界概览",
        "text": "测试", "image_hint": "测试", "image_prompt": "测试",
        "approved": False,
    })

    approve_slide("cyberpunk", 1, assets_dir=tmp_path)

    loaded = load_slide_json(slides_dir, 1)
    assert loaded["approved"] is True


def test_approve_slides(tmp_path):
    """测试审核主题所有 slides。"""
    slides_dir = tmp_path / "cyberpunk" / "slides"
    for i in range(1, 4):
        save_slide_json(slides_dir, i, {
            "theme_id": "cyberpunk", "index": i, "role": f"角色{i}",
            "text": "测试", "image_hint": "测试", "image_prompt": "测试",
            "approved": False,
        })

    approve_slides("cyberpunk", assets_dir=tmp_path)

    for i in range(1, 4):
        loaded = load_slide_json(slides_dir, i)
        assert loaded["approved"] is True


# ── Status 显示测试 ──

from generate_theme_assets import show_status


def test_show_status_includes_slides(tmp_path, capsys, monkeypatch):
    """测试 status 输出包含 slides 信息。"""
    monkeypatch.setattr("generate_theme_assets.ASSETS_DIR", tmp_path)

    theme_dir = tmp_path / "cyberpunk"
    theme_dir.mkdir()
    (theme_dir / "concept.png").touch()
    save_meta(theme_dir, {"theme_id": "cyberpunk", "approved": True, "size": "2688x1536"})

    slides_dir = theme_dir / "slides"
    for i in range(1, 3):
        save_slide_json(slides_dir, i, {
            "theme_id": "cyberpunk", "index": i, "role": f"角色{i}",
            "text": "测试", "image_hint": "测试", "image_prompt": "测试",
            "approved": i == 1,
        })

    show_status()

    output = capsys.readouterr().out
    assert "cyberpunk" in output
    assert "slides" in output.lower() or "slide" in output.lower()
