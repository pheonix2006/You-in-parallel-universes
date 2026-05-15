"""PipelineGraph — unified LangGraph for the full script-to-comic pipeline.

Flow: START → script_node → prompt_node → [condense_node] → comic_node → [route] → save_node → END
                                                          ↑                    │
                                                          └── revise_node ←────┘ (sensitive retry)
"""

from langgraph.graph import StateGraph, START, END

from app.graphs.state import WorkflowState
from app.nodes.script_node import script_node
from app.nodes.prompt_node import prompt_node
from app.nodes.comic_node import comic_node
from app.nodes.save_node import save_node
from app.nodes.condense_node import condense_node
from app.nodes.revise_node import revise_node
from app.prompts.comic_prompt import count_tokens, MAX_PROMPT_TOKENS


def _route_on_token_limit(state: WorkflowState) -> str:
    """Route after prompt_node: condense if prompt exceeds token limit."""
    if state.get("errors"):
        return END
    prompt = state.get("comic_prompt", "")
    if count_tokens(prompt) > MAX_PROMPT_TOKENS:
        return "condense_node"
    return "comic_node"


def _route_after_condense(state: WorkflowState) -> str:
    """Route after condense_node: stop on errors, otherwise proceed to comic."""
    if state.get("errors"):
        return END
    return "comic_node"


def _route_after_comic(state: WorkflowState) -> str:
    """Route after comic_node: save on success, revise on sensitive, else end."""
    if state.get("image_base64"):
        return "save_node"
    if state.get("sensitive_retry", 0) == 1:
        return "revise_node"
    return END


def build_pipeline_graph():
    """Build unified pipeline graph: script -> prompt -> comic -> save."""
    builder = StateGraph(WorkflowState)
    builder.add_node("script_node", script_node)
    builder.add_node("prompt_node", prompt_node)
    builder.add_node("condense_node", condense_node)
    builder.add_node("comic_node", comic_node)
    builder.add_node("save_node", save_node)
    builder.add_node("revise_node", revise_node)

    builder.add_edge(START, "script_node")
    builder.add_edge("script_node", "prompt_node")
    builder.add_conditional_edges("prompt_node", _route_on_token_limit)
    builder.add_conditional_edges("condense_node", _route_after_condense)
    builder.add_conditional_edges("comic_node", _route_after_comic)
    builder.add_edge("revise_node", "prompt_node")
    builder.add_edge("save_node", END)

    return builder.compile()
