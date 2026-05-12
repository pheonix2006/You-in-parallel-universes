"""Script generation node — LLM call for story + comic script.

[DEPRECATED] 此节点属于旧版 Graph 调用链路（script.py -> script_graph -> script_node），
仅使用 llm.chat() 纯文本调用，不支持摄像头照片传入。
当前在用的是 script_stream.py 路由，直接调用 llm.chat_stream(image_base64=...)。
"""
import logging
from langchain_core.runnables import RunnableConfig
from app.graphs.state import WorkflowState
from app.prompts.script_prompt import build_system_prompt
from app.prompts.theme_packs import get_theme_by_id
from app.services.llm_client import LLMClient
from app.services.script_service import validate_and_finalize

logger = logging.getLogger(__name__)

_USER_TEXT = "基于用户照片创作一个有趣的短篇漫画故事。仅输出 JSON。"


async def script_node(state: WorkflowState, config: RunnableConfig) -> dict:
    """Call GLM-4.6V to generate story + 3-6 panel comic script."""
    settings = config["configurable"]["settings"]

    # Look up theme world_setting if theme_id is present
    world_setting = ""
    theme_id = state.get("theme_id")
    if theme_id:
        theme = get_theme_by_id(theme_id)
        if theme:
            world_setting = theme["world_setting"]

    system_prompt = build_system_prompt(world_setting=world_setting)

    llm = LLMClient(settings)

    response = await llm.chat(
        system_prompt=system_prompt,
        user_text=_USER_TEXT,
        temperature=0.9,
    )

    if response.finish_reason == "length":
        raise ValueError(
            f"LLM response truncated (finish_reason=length). "
            f"Consider increasing vision_llm_max_tokens (current: {settings.vision_llm_max_tokens})"
        )

    data = validate_and_finalize(response.content)

    return {
        "slang": data["slang"],
        "origin": data["origin"],
        "explanation": data["explanation"],
        "panel_count": data["panel_count"],
        "panels": data["panels"],
    }
