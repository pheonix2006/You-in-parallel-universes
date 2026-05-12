"""Tests for script_node — LangGraph node for script generation."""

import json
from unittest.mock import MagicMock, AsyncMock, patch

import pytest

from app.nodes.script_node import script_node
from app.services.llm_client import LLMResponse


def _make_config(settings):
    return {"configurable": {"settings": settings}}


@pytest.mark.asyncio
async def test_script_node_valid_response_returns_state_update(tmp_data_dir):
    """script_node returns script data on valid LLM response."""
    from app.config import Settings
    settings = Settings()
    mock_data = {
        "slang": "Break a leg",
        "origin": "Western theater",
        "explanation": "Good luck wish",
        "panel_count": 4,
        "panels": [{"scene": f"Scene {i}", "dialogue": ""} for i in range(4)],
    }

    import unittest.mock as mock
    with mock.patch("app.nodes.script_node.LLMClient") as MockClient:
        instance = MockClient.return_value
        instance.chat = mock.AsyncMock(
            return_value=LLMResponse(
                content=json.dumps(mock_data),
                model="glm-4.6v",
            )
        )
        MockClient.extract_json_from_content = staticmethod(
            lambda c: json.loads(c) if isinstance(c, str) else c
        )

        result = await script_node({"trigger": "ok_gesture"}, _make_config(settings))

    assert result["slang"] == "Break a leg"
    assert result["panel_count"] == 4
    assert len(result["panels"]) == 4


@pytest.mark.asyncio
async def test_script_node_invalid_panel_count_raises_value_error(tmp_data_dir):
    """script_node raises ValueError when panel_count is outside 3-6."""
    from app.config import Settings
    settings = Settings()
    mock_data = {
        "slang": "Test",
        "origin": "Test",
        "explanation": "Test",
        "panel_count": 2,
        "panels": [{"scene": "A", "dialogue": ""}],
    }

    import unittest.mock as mock
    with mock.patch("app.nodes.script_node.LLMClient") as MockClient:
        instance = MockClient.return_value
        instance.chat = mock.AsyncMock(
            return_value=LLMResponse(content=json.dumps(mock_data), model="glm-4.6v")
        )
        MockClient.extract_json_from_content = staticmethod(
            lambda c: json.loads(c) if isinstance(c, str) else c
        )

        with pytest.raises(ValueError, match="Invalid panel_count"):
            await script_node({"trigger": "ok_gesture"}, _make_config(settings))


@pytest.mark.asyncio
async def test_script_node_panel_count_mismatch_raises_value_error(tmp_data_dir):
    """script_node raises ValueError when panels length != panel_count."""
    from app.config import Settings
    settings = Settings()
    mock_data = {
        "slang": "Test",
        "origin": "Test",
        "explanation": "Test",
        "panel_count": 4,
        "panels": [{"scene": "A", "dialogue": ""}],  # only 1 panel
    }

    import unittest.mock as mock
    with mock.patch("app.nodes.script_node.LLMClient") as MockClient:
        instance = MockClient.return_value
        instance.chat = mock.AsyncMock(
            return_value=LLMResponse(content=json.dumps(mock_data), model="glm-4.6v")
        )
        MockClient.extract_json_from_content = staticmethod(
            lambda c: json.loads(c) if isinstance(c, str) else c
        )

        with pytest.raises(ValueError, match="panels length"):
            await script_node({"trigger": "ok_gesture"}, _make_config(settings))


@pytest.mark.asyncio
async def test_script_node_valid_6_panels(tmp_data_dir):
    """script_node accepts 6 panels (upper bound)."""
    from app.config import Settings
    settings = Settings()
    mock_data = {
        "slang": "Test",
        "origin": "Test",
        "explanation": "Test",
        "panel_count": 6,
        "panels": [{"scene": f"S{i}", "dialogue": ""} for i in range(6)],
    }

    import unittest.mock as mock
    with mock.patch("app.nodes.script_node.LLMClient") as MockClient:
        instance = MockClient.return_value
        instance.chat = mock.AsyncMock(
            return_value=LLMResponse(content=json.dumps(mock_data), model="glm-4.6v")
        )
        MockClient.extract_json_from_content = staticmethod(
            lambda c: json.loads(c) if isinstance(c, str) else c
        )

        result = await script_node({"trigger": "ok_gesture"}, _make_config(settings))

    assert result["panel_count"] == 6
    assert len(result["panels"]) == 6


@pytest.mark.asyncio
async def test_script_node_success_adds_to_blacklist(tmp_data_dir):
    """N-01: 成功后 slang 加入黑名单"""
    from app.config import Settings
    settings = Settings()
    mock_data = {
        "slang": "Break a leg", "origin": "Western theater",
        "explanation": "Good luck wish", "panel_count": 4,
        "panels": [{"scene": f"Scene {i}", "dialogue": ""} for i in range(4)],
    }
    mock_bl = MagicMock()
    mock_bl.get_recent.return_value = []
    mock_bl.add = MagicMock()
    with patch("app.nodes.script_node.SlangBlacklist") as MockBL, \
         patch("app.nodes.script_node.LLMClient") as MockClient:
        MockBL.return_value = mock_bl
        MockClient.return_value.chat = AsyncMock(
            return_value=LLMResponse(content=json.dumps(mock_data), model="glm-4.6v")
        )
        MockClient.extract_json_from_content = staticmethod(lambda c: json.loads(c))
        await script_node({"trigger": "ok_gesture"}, _make_config(settings))
    mock_bl.get_recent.assert_called_once_with(50)
    mock_bl.add.assert_called_once_with("Break a leg")


@pytest.mark.asyncio
async def test_script_node_failure_does_not_add_to_blacklist(tmp_data_dir):
    """N-02: 失败时不写入黑名单"""
    from app.config import Settings
    settings = Settings()
    mock_data = {"slang": "Bad", "origin": "T", "explanation": "T",
                 "panel_count": 2, "panels": [{"scene": "A", "dialogue": ""}]}
    mock_bl = MagicMock()
    mock_bl.get_recent.return_value = []
    with patch("app.nodes.script_node.SlangBlacklist") as MockBL, \
         patch("app.nodes.script_node.LLMClient") as MockClient:
        MockBL.return_value = mock_bl
        MockClient.return_value.chat = AsyncMock(
            return_value=LLMResponse(content=json.dumps(mock_data), model="glm-4.6v")
        )
        MockClient.extract_json_from_content = staticmethod(lambda c: json.loads(c))
        with pytest.raises(ValueError, match="Invalid panel_count"):
            await script_node({"trigger": "ok_gesture"}, _make_config(settings))
    mock_bl.add.assert_not_called()


@pytest.mark.asyncio
async def test_script_node_uses_blacklist_in_prompt(tmp_data_dir):
    """N-03: system_prompt 包含历史 slang"""
    from app.config import Settings
    settings = Settings()
    mock_data = {"slang": "New", "origin": "T", "explanation": "T",
                 "panel_count": 4, "panels": [{"scene": f"S{i}", "dialogue": ""} for i in range(4)]}
    mock_bl = MagicMock()
    mock_bl.get_recent.return_value = ["Old A", "Old B"]
    captured = {}
    async def capture(system_prompt, **kw):
        captured["sp"] = system_prompt
        return LLMResponse(content=json.dumps(mock_data), model="glm-4.6v")
    with patch("app.nodes.script_node.SlangBlacklist") as MockBL, \
         patch("app.nodes.script_node.LLMClient") as MockClient:
        MockBL.return_value = mock_bl
        MockClient.return_value.chat = capture
        MockClient.extract_json_from_content = staticmethod(lambda c: json.loads(c))
        await script_node({"trigger": "ok_gesture"}, _make_config(settings))
    assert "Old A" in captured["sp"]
    assert "Old B" in captured["sp"]
    assert "不要选择以下已使用过的表达" in captured["sp"]


@pytest.mark.asyncio
async def test_script_node_empty_blacklist_uses_base_prompt(tmp_data_dir):
    """N-04: 空黑名单时用原始 prompt"""
    from app.config import Settings
    from app.prompts.script_prompt import build_system_prompt
    base_prompt = build_system_prompt([])
    settings = Settings()
    mock_data = {"slang": "Fresh", "origin": "T", "explanation": "T",
                 "panel_count": 4, "panels": [{"scene": f"S{i}", "dialogue": ""} for i in range(4)]}
    mock_bl = MagicMock()
    mock_bl.get_recent.return_value = []
    captured = None
    async def capture(system_prompt, **kw):
        nonlocal captured
        captured = system_prompt
        return LLMResponse(content=json.dumps(mock_data), model="glm-4.6v")
    with patch("app.nodes.script_node.SlangBlacklist") as MockBL, \
         patch("app.nodes.script_node.LLMClient") as MockClient:
        MockBL.return_value = mock_bl
        MockClient.return_value.chat = capture
        MockClient.extract_json_from_content = staticmethod(lambda c: json.loads(c))
        await script_node({"trigger": "ok_gesture"}, _make_config(settings))
    assert captured == base_prompt
    assert "不要选择以下已使用过的表达" not in captured


@pytest.mark.asyncio
async def test_script_node_with_theme_id_injects_world_setting(tmp_data_dir):
    """N-05: theme_id 存在时 prompt 包含对应的 world_setting。"""
    from app.config import Settings
    settings = Settings()
    mock_data = {"slang": "Test", "origin": "T", "explanation": "T",
                 "panel_count": 4, "panels": [{"scene": f"S{i}", "dialogue": ""} for i in range(4)]}
    mock_bl = MagicMock()
    mock_bl.get_recent.return_value = []
    captured = {}
    async def capture(system_prompt, **kw):
        captured["sp"] = system_prompt
        return LLMResponse(content=json.dumps(mock_data), model="glm-4.6v")
    with patch("app.nodes.script_node.SlangBlacklist") as MockBL, \
         patch("app.nodes.script_node.LLMClient") as MockClient:
        MockBL.return_value = mock_bl
        MockClient.return_value.chat = capture
        MockClient.extract_json_from_content = staticmethod(lambda c: json.loads(c))
        result = await script_node(
            {"trigger": "ok_gesture", "theme_id": "cyberpunk"},
            _make_config(settings),
        )
    assert "neon-lit megacity" in captured["sp"]
    assert "世界设定" in captured["sp"]
    assert result["slang"] == "Test"


@pytest.mark.asyncio
async def test_script_node_with_unknown_theme_id_no_world_setting(tmp_data_dir):
    """N-06: theme_id 不存在时不注入 world_setting。"""
    from app.config import Settings
    from app.prompts.script_prompt import build_system_prompt
    base_prompt = build_system_prompt([])
    settings = Settings()
    mock_data = {"slang": "Test", "origin": "T", "explanation": "T",
                 "panel_count": 4, "panels": [{"scene": f"S{i}", "dialogue": ""} for i in range(4)]}
    mock_bl = MagicMock()
    mock_bl.get_recent.return_value = []
    captured = None
    async def capture(system_prompt, **kw):
        nonlocal captured
        captured = system_prompt
        return LLMResponse(content=json.dumps(mock_data), model="glm-4.6v")
    with patch("app.nodes.script_node.SlangBlacklist") as MockBL, \
         patch("app.nodes.script_node.LLMClient") as MockClient:
        MockBL.return_value = mock_bl
        MockClient.return_value.chat = capture
        MockClient.extract_json_from_content = staticmethod(lambda c: json.loads(c))
        await script_node(
            {"trigger": "ok_gesture", "theme_id": "nonexistent"},
            _make_config(settings),
        )
    assert captured == base_prompt
    assert "世界设定" not in captured


@pytest.mark.asyncio
async def test_script_node_without_theme_id_no_world_setting(tmp_data_dir):
    """N-07: 无 theme_id 时不注入 world_setting。"""
    from app.config import Settings
    from app.prompts.script_prompt import build_system_prompt
    base_prompt = build_system_prompt([])
    settings = Settings()
    mock_data = {"slang": "Test", "origin": "T", "explanation": "T",
                 "panel_count": 4, "panels": [{"scene": f"S{i}", "dialogue": ""} for i in range(4)]}
    mock_bl = MagicMock()
    mock_bl.get_recent.return_value = []
    captured = None
    async def capture(system_prompt, **kw):
        nonlocal captured
        captured = system_prompt
        return LLMResponse(content=json.dumps(mock_data), model="glm-4.6v")
    with patch("app.nodes.script_node.SlangBlacklist") as MockBL, \
         patch("app.nodes.script_node.LLMClient") as MockClient:
        MockBL.return_value = mock_bl
        MockClient.return_value.chat = capture
        MockClient.extract_json_from_content = staticmethod(lambda c: json.loads(c))
        await script_node({"trigger": "ok_gesture"}, _make_config(settings))
    assert captured == base_prompt
