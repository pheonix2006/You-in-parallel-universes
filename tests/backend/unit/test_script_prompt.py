"""System prompt tests for free story generation."""

from app.prompts.script_prompt import build_system_prompt


def test_prompt_contains_photo_analysis_section():
    """System prompt must include photo analysis instructions."""
    prompt = build_system_prompt()
    assert "照片分析" in prompt
    assert "面部表情" in prompt
    assert "身体姿势" in prompt


def test_prompt_contains_language_detection_rule():
    """System prompt must include language detection instructions."""
    prompt = build_system_prompt()
    assert "语言检测" in prompt
    assert "亚洲" in prompt
    assert "中文" in prompt
    assert "英文" in prompt


def test_prompt_contains_story_creation_task():
    """System prompt instructs story creation, not idiom selection."""
    prompt = build_system_prompt()
    assert "有趣" in prompt
    assert "叙事弧线" in prompt
    assert "成语" not in prompt
    assert "谚语" not in prompt
    assert "blacklist" not in prompt


def test_prompt_requests_json_output():
    """System prompt requires JSON output with story-oriented field names."""
    prompt = build_system_prompt()
    assert "JSON" in prompt
    assert "title" in prompt
    assert "theme" in prompt
    assert "synopsis" in prompt
    assert "panel_count" in prompt
    assert "panels" in prompt


def test_prompt_language_rule_with_world_setting():
    """Language detection rule present even with world setting."""
    prompt = build_system_prompt(world_setting="Cyberpunk city")
    assert "语言检测" in prompt
    assert "世界设定" in prompt
    assert "Cyberpunk" in prompt


def test_prompt_no_blacklist_section():
    """No blacklist section in any prompt variant."""
    prompt = build_system_prompt()
    assert "不要选择以下已使用过的表达" not in prompt
    assert "黑名单" not in prompt


def test_prompt_no_world_setting_without_param():
    """No world setting section when param is empty."""
    prompt = build_system_prompt()
    assert "世界设定" not in prompt


def test_prompt_world_setting_injects_section():
    """World setting appears as a section when provided."""
    prompt = build_system_prompt(world_setting="A cyberpunk megacity")
    assert "世界设定" in prompt
    assert "A cyberpunk megacity" in prompt
    assert "自然融入该世界" in prompt
