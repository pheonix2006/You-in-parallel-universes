"""Comic generation node — text-to-image with sensitive content retry support."""

import logging

from langchain_core.runnables import RunnableConfig

from app.graphs.state import WorkflowState
from app.services.image_gen_client import ImageGenClient, ImageGenApiError

logger = logging.getLogger(__name__)

COMIC_SIZE = "2688*1536"

_SENSITIVE_KEYWORDS = ("sensitive", "flagged")


async def comic_node(state: WorkflowState, config: RunnableConfig) -> dict:
    """Call image gen API. On sensitive error, return retry signal instead of raising.

    Returns: {"image_base64": str} on success, {"sensitive_retry": int} on sensitive error.
    Raises: ImageGenApiError (non-sensitive), ImageGenTimeoutError.
    """
    settings = config["configurable"]["settings"]
    img_client = ImageGenClient(settings)
    reference_image = state.get("reference_image")

    try:
        if reference_image:
            image_base64 = await img_client.generate(
                prompt=state["comic_prompt"],
                image_base64=reference_image,
                size=COMIC_SIZE,
            )
        else:
            image_base64 = await img_client.generate_from_text(
                prompt=state["comic_prompt"],
                size=COMIC_SIZE,
            )
        logger.info("Comic image generated: %d characters", len(image_base64))
        return {
            "image_base64": image_base64,
            "_trace_input": {
                "comic_prompt": state["comic_prompt"],
                "size": COMIC_SIZE,
                "mode": "img2img" if reference_image else "text2img",
            },
        }

    except ImageGenApiError as exc:
        error_msg = str(exc).lower()
        if any(kw in error_msg for kw in _SENSITIVE_KEYWORDS):
            retry_count = state.get("sensitive_retry", 0) + 1
            logger.warning(
                "Sensitive content flagged (retry %d/1): %s",
                retry_count, exc,
            )
            if retry_count <= 1:
                # 返回重试标记，由 graph 路由到 revise_node
                return {
                    "sensitive_retry": retry_count,
                    "_trace_input": {
                        "prompt_length": len(state["comic_prompt"]),
                        "size": COMIC_SIZE,
                        "mode": "img2img" if reference_image else "text2img",
                        "error": str(exc),
                    },
                }
            # 已重试过，放弃
            logger.error("Image gen still sensitive after retry, giving up: %s", exc)
        raise
