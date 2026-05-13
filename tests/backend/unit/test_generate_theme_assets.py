"""主题素材生成脚本的单元测试。"""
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
