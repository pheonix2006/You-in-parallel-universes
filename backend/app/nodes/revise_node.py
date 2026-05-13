"""漫画脚本去敏改写节点——当图片生成因敏感内容被拒绝时自动触发。

使用与 script 节点相同的 LLM 配置，改写画格中的敏感描述后
自动回到 prompt_node 重建提示词，再重试图片生成（仅一次）。
"""

import json
import logging

from langchain_core.runnables import RunnableConfig

from app.graphs.state import WorkflowState
from app.prompts.revise_prompt import REVISE_SYSTEM_PROMPT
from app.services.llm_client import LLMClient

logger = logging.getLogger(__name__)


async def revise_node(state: WorkflowState, config: RunnableConfig) -> dict:
    """用 LLM 改写画格内容，去除可能触发审核的敏感元素。

    Returns: {"panels": list[dict], "comic_prompt": ""}
    """
    settings = config["configurable"]["settings"]
    panels = state["panels"]

    user_text = f"以下是需要修改的漫画画格：\n{json.dumps(panels, ensure_ascii=False, indent=2)}"

    llm = LLMClient(settings)
    response = await llm.chat(
        system_prompt=REVISE_SYSTEM_PROMPT,
        user_text=user_text,
        temperature=0.3,
    )

    data = LLMClient.extract_json_from_content(response.content)

    if "panels" not in data:
        raise ValueError("LLM 改写返回中缺少 panels 字段")

    revised_panels = data["panels"]
    logger.info(
        "Panels revised for sensitive content: %d panels rewritten",
        len(revised_panels),
    )

    # 清空 comic_prompt，让 prompt_node 用新 panels 重建
    return {
        "panels": revised_panels,
        "comic_prompt": "",
        "_trace_input": {
            "system_prompt": REVISE_SYSTEM_PROMPT,
            "user_text": user_text,
            "temperature": 0.3,
            "original_panel_count": len(panels),
        },
    }
