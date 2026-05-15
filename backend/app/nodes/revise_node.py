"""Comic script sensitivity revision node — automatically triggered when image generation
is rejected due to sensitive content.

Uses the same LLM configuration as the script node, rewrites sensitive descriptions
in panels, then returns to prompt_node to rebuild the prompt and retry image generation
(one retry only).
"""

import json
import logging

from langchain_core.runnables import RunnableConfig

from app.graphs.state import WorkflowState
from app.prompts.revise_prompt import REVISE_SYSTEM_PROMPT
from app.services.llm_client import LLMClient

logger = logging.getLogger(__name__)


async def revise_node(state: WorkflowState, config: RunnableConfig) -> dict:
    """Use LLM to rewrite panel content, removing elements that may trigger content moderation.

    Returns: {"panels": list[dict], "comic_prompt": ""}
    """
    settings = config["configurable"]["settings"]
    panels = state["panels"]

    user_text = f"Here are the comic panels that need revision:\n{json.dumps(panels, ensure_ascii=False, indent=2)}"

    llm = LLMClient(settings)
    response = await llm.chat(
        system_prompt=REVISE_SYSTEM_PROMPT,
        user_text=user_text,
        temperature=0.3,
    )

    data = LLMClient.extract_json_from_content(response.content)

    if "panels" not in data:
        raise ValueError("LLM revision response is missing the panels field")

    revised_panels = data["panels"]
    logger.info(
        "Panels revised for sensitive content: %d panels rewritten",
        len(revised_panels),
    )

    # Clear comic_prompt so prompt_node rebuilds with the new panels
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
