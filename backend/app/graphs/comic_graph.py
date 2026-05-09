"""ComicGraph -- LangGraph StateGraph for full comic generation pipeline.

支持敏感内容自动重试：图片生成被审核拒绝时，自动改写画格后重试一次。
"""

from langgraph.graph import StateGraph, START, END

from app.graphs.state import WorkflowState
from app.nodes.prompt_node import prompt_node
from app.nodes.comic_node import comic_node
from app.nodes.save_node import save_node
from app.nodes.revise_node import revise_node


def _route_after_comic(state: WorkflowState) -> str:
    """图片生成后的路由：成功→保存，敏感审核→改写重试，其他→结束。"""
    if state.get("image_base64"):
        return "save_node"
    if state.get("sensitive_retry", 0) == 1:
        return "revise_node"
    return END


def build_comic_graph():
    """Build comic generation Graph:
    START -> prompt_node -> comic_node -> [save_node | revise_node -> prompt_node -> ...]
    """
    builder = StateGraph(WorkflowState)
    builder.add_node("prompt_node", prompt_node)
    builder.add_node("comic_node", comic_node)
    builder.add_node("save_node", save_node)
    builder.add_node("revise_node", revise_node)

    builder.add_edge(START, "prompt_node")
    builder.add_edge("prompt_node", "comic_node")
    builder.add_conditional_edges("comic_node", _route_after_comic)
    builder.add_edge("revise_node", "prompt_node")
    builder.add_edge("save_node", END)

    return builder.compile()
