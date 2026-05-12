"""Tests for trace sanitization — storage vs display policies."""
from app.graphs.trace_collector import _sanitize_for_storage


def test_sanitize_preserves_short_strings():
    data = {"slang": "Break a leg", "panel_count": 4}
    result = _sanitize_for_storage(data)
    assert result["slang"] == "Break a leg"
    assert result["panel_count"] == 4


def test_sanitize_replaces_base64_image():
    data = {"image_base64": "data:image/png;base64," + "A" * 1000}
    result = _sanitize_for_storage(data)
    assert "data:image/png;base64" not in result["image_base64"]
    assert result["image_base64"].startswith("<image:")


def test_sanitize_preserves_system_prompt():
    """System prompts (long text, not base64) should be preserved."""
    data = {"system_prompt": "You are a creative writer. " * 50}
    result = _sanitize_for_storage(data)
    assert result["system_prompt"] == data["system_prompt"]


def test_sanitize_truncates_very_large_strings():
    """Non-image strings > 100K chars should be truncated."""
    data = {"raw_output": "x" * 200_000}
    result = _sanitize_for_storage(data)
    assert len(result["raw_output"]) < 1000
    assert "truncated" in result["raw_output"]
