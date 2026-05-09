"""ScriptGraph contract tests — compiled graph with fake LLM responses.

Tests the compiled ScriptGraph pipeline: START -> script_node -> END
using mocked LLM responses to validate contract invariants without real API calls.
"""

import json
import os

import pytest

from app.config import Settings
from app.graphs.script_graph import build_script_graph
from app.services.llm_client import LLMResponse


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_settings(tmp_path) -> Settings:
    """Create a Settings instance pointing to tmp directories."""
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    blacklist_file = data_dir / "slang_blacklist.json"
    blacklist_file.write_text('{"entries": []}', encoding="utf-8")

    env_vars = {
        "SLANG_BLACKLIST_FILE": str(blacklist_file),
        "COMIC_STORAGE_DIR": str(data_dir / "comics"),
        "HISTORY_FILE": str(data_dir / "history.json"),
        "TRACE_DIR": str(data_dir / "traces"),
        "TRACE_ENABLED": "false",
        "OPENAI_API_KEY": "test-key",
    }
    for k, v in env_vars.items():
        os.environ[k] = v

    # Clear cached settings so new env vars take effect
    from app.dependencies import get_cached_settings
    get_cached_settings.cache_clear()

    return Settings()


def _make_llm_json(panel_count: int, panels_count: int | None = None) -> str:
    """Build a fake LLM JSON response with the given panel configuration.

    Args:
        panel_count: The panel_count value in the JSON.
        panels_count: Number of panel objects to include. Defaults to panel_count.
    """
    if panels_count is None:
        panels_count = panel_count

    panels = []
    for i in range(panels_count):
        panels.append({
            "scene": f"Scene description for panel {i + 1}.",
            "dialogue": f"Character: 'Line {i + 1}'",
        })

    return json.dumps({
        "slang": "Test Slang",
        "origin": "Test Origin",
        "explanation": "Test Explanation",
        "panel_count": panel_count,
        "panels": panels,
    })


# ---------------------------------------------------------------------------
# Contract tests
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("panel_count", [3, 4, 6])
@pytest.mark.asyncio
async def test_script_graph_accepts_valid_panel_counts(tmp_path, panel_count):
    """ScriptGraph should succeed for valid panel_count values (3, 4, 6)."""
    settings = _make_settings(tmp_path)
    graph = build_script_graph()

    fake_content = _make_llm_json(panel_count)
    fake_response = LLMResponse(
        content=fake_content,
        model="test-model",
        finish_reason="stop",
    )

    from unittest.mock import AsyncMock, patch

    with patch("app.nodes.script_node.LLMClient") as MockLLM:
        instance = MockLLM.return_value
        instance.chat = AsyncMock(return_value=fake_response)

        result = await graph.ainvoke(
            {},
            config={"configurable": {"settings": settings}},
        )

    assert result["slang"] == "Test Slang"
    assert result["panel_count"] == panel_count
    assert len(result["panels"]) == panel_count
    assert result["origin"] == "Test Origin"
    assert result["explanation"] == "Test Explanation"


@pytest.mark.asyncio
async def test_script_graph_rejects_invalid_panel_count(tmp_path):
    """ScriptGraph should raise ValueError when panel_count=2 (below min=3)."""
    settings = _make_settings(tmp_path)
    graph = build_script_graph()

    fake_content = _make_llm_json(panel_count=2)
    fake_response = LLMResponse(
        content=fake_content,
        model="test-model",
        finish_reason="stop",
    )

    from unittest.mock import AsyncMock, patch

    with patch("app.nodes.script_node.LLMClient") as MockLLM:
        instance = MockLLM.return_value
        instance.chat = AsyncMock(return_value=fake_response)

        with pytest.raises(ValueError, match="Invalid panel_count: 2, must be 3-6"):
            await graph.ainvoke(
                {},
                config={"configurable": {"settings": settings}},
            )


@pytest.mark.asyncio
async def test_script_graph_rejects_panel_count_mismatch(tmp_path):
    """ScriptGraph should raise ValueError when panels length != panel_count."""
    settings = _make_settings(tmp_path)
    graph = build_script_graph()

    # panel_count=4 but only 3 panels
    fake_content = _make_llm_json(panel_count=4, panels_count=3)
    fake_response = LLMResponse(
        content=fake_content,
        model="test-model",
        finish_reason="stop",
    )

    from unittest.mock import AsyncMock, patch

    with patch("app.nodes.script_node.LLMClient") as MockLLM:
        instance = MockLLM.return_value
        instance.chat = AsyncMock(return_value=fake_response)

        with pytest.raises(ValueError, match=r"panels length \(3\) != panel_count \(4\)"):
            await graph.ainvoke(
                {},
                config={"configurable": {"settings": settings}},
            )
