"""Script generation shared logic — used by both script_node and script_stream."""

import logging

from app.prompts.script_prompt import build_system_prompt
from app.services.llm_client import LLMClient

logger = logging.getLogger(__name__)


def build_script_context(settings, world_setting: str = "") -> str:
    """构建 system_prompt（无黑名单）。"""
    return build_system_prompt(world_setting=world_setting)


def validate_and_finalize(content: str) -> dict:
    """JSON 提取 + 字段映射 + panel_count/panels 校验。"""
    data = LLMClient.extract_json_from_content(content)

    # LLM 输出 title/theme/synopsis -> 映射为 API 字段 slang/origin/explanation
    _FIELD_MAP = {"title": "slang", "theme": "origin", "synopsis": "explanation"}
    for llm_key, api_key in _FIELD_MAP.items():
        if llm_key in data:
            data[api_key] = data.pop(llm_key)

    panel_count = data.get("panel_count", 0)
    panels = data.get("panels", [])
    if not (3 <= panel_count <= 6):
        raise ValueError(f"Invalid panel_count: {panel_count}, must be 3-6")
    if len(panels) != panel_count:
        raise ValueError(f"panels length ({len(panels)}) != panel_count ({panel_count})")

    slang = data["slang"]
    logger.info("Script validated: slang='%s', panels=%d", slang, panel_count)
    return data
