"""Tests for script_service — shared script generation logic."""

import json
import pytest

from app.services.script_service import build_script_context, validate_and_finalize


class TestBuildScriptContextNoBlacklist:
    def test_returns_prompt_only(self, tmp_data_dir):
        """build_script_context returns str — no blacklist."""
        from app.config import Settings
        settings = Settings()
        result = build_script_context(settings)
        assert isinstance(result, str)
        assert len(result) > 100
        assert "照片分析" in result

    def test_world_setting_passed(self, tmp_data_dir):
        from app.config import Settings
        settings = Settings()
        prompt = build_script_context(settings, world_setting="A neon-lit megacity")
        assert "A neon-lit megacity" in prompt
        assert "世界设定" in prompt

    def test_no_world_setting(self, tmp_data_dir):
        from app.config import Settings
        settings = Settings()
        prompt = build_script_context(settings)
        assert "世界设定" not in prompt


class TestValidateAndFinalizeNoBlacklist:
    def test_valid_4_panels_no_blacklist_call(self):
        content = json.dumps({
            "slang": "My Fun Story", "origin": "Cyberpunk World",
            "explanation": "A hilarious mix-up",
            "panel_count": 4,
            "panels": [{"scene": f"S{i}", "dialogue": ""} for i in range(4)],
        })
        result = validate_and_finalize(content)
        assert result["slang"] == "My Fun Story"
        assert result["panel_count"] == 4

    def test_invalid_panel_count_raises(self):
        content = json.dumps({
            "slang": "Bad", "origin": "T", "explanation": "T",
            "panel_count": 2, "panels": [{"scene": "A", "dialogue": ""}],
        })
        with pytest.raises(ValueError, match="Invalid panel_count"):
            validate_and_finalize(content)

    def test_panel_count_mismatch_raises(self):
        content = json.dumps({
            "slang": "Bad", "origin": "T", "explanation": "T",
            "panel_count": 4, "panels": [{"scene": "A", "dialogue": ""}],
        })
        with pytest.raises(ValueError, match="panels length"):
            validate_and_finalize(content)
