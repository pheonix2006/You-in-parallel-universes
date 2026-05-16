"""Script generation node — LLM streaming call for story + comic script.

Uses chat_stream() for SSE-compatible streaming via LangGraph get_stream_writer().
"""
import logging
from langchain_core.runnables import RunnableConfig
from langgraph.config import get_stream_writer

from app.graphs.state import WorkflowState
from app.prompts.script_prompt import build_system_prompt
from app.prompts.theme_packs import get_theme_by_id, get_random_theme
from app.services.llm_client import LLMClient
from app.services.script_service import validate_and_finalize

logger = logging.getLogger(__name__)

_USER_TEXT = "Create a fun short comic story based on the user's photo. Output JSON only."


async def script_node(state: WorkflowState, config: RunnableConfig) -> dict:
    """Call vision LLM to generate story + 3-6 panel comic script via streaming.

    Uses get_stream_writer() to emit custom events consumed by the SSE router:
      - {"event": "theme", ...} — theme pack info
      - {"event": "thinking", "text": ...} — LLM reasoning
      - {"event": "script", ...} — final script data
    """
    settings = config["configurable"]["settings"]
    writer = get_stream_writer()

    # Resolve theme — fallback to random if theme_id missing or unknown
    theme_id = state.get("theme_id")
    if theme_id:
        theme = get_theme_by_id(theme_id)
    else:
        theme = None

    if not theme:
        theme = get_random_theme()

    world_setting = theme["world_setting"]

    # Emit theme event
    if writer:
        writer({"event": "theme", "theme_id": theme["id"], "theme_name_zh": theme["name_zh"]})

    system_prompt = build_system_prompt(world_setting=world_setting)
    image_base64 = state.get("captured_image") or None

    llm = LLMClient(settings)
    reasoning_text = ""
    content_text = ""

    async for chunk in llm.chat_stream(
        system_prompt=system_prompt,
        user_text=_USER_TEXT,
        temperature=0.9,
        image_base64=image_base64,
    ):
        if chunk.type == "thinking" and writer:
            writer({"event": "thinking", "text": chunk.text})
        elif chunk.type == "done":
            reasoning_text = chunk.reasoning
            content_text = chunk.content
        elif chunk.type == "error":
            raise ValueError(f"LLM streaming error: {chunk.text}")

    if not content_text:
        raise ValueError("LLM returned empty content")

    data = validate_and_finalize(content_text)

    # Emit script event
    if writer:
        writer({"event": "script", **data})

    return {
        "slang": data["slang"],
        "origin": data["origin"],
        "explanation": data["explanation"],
        "panel_count": data["panel_count"],
        "panels": data["panels"],
        "theme_id": theme["id"],
        "theme_name_zh": theme["name_zh"],
        "reasoning_content": reasoning_text,
        "_trace_input": {
            "system_prompt": system_prompt,
            "user_text": _USER_TEXT,
            "temperature": 0.9,
            "has_image": bool(image_base64),
        },
    }
