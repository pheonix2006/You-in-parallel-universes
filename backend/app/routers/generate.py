"""POST /api/generate — unified SSE endpoint for full pipeline.

Triggers: OK gesture → photo → PipelineGraph (script + comic) → SSE stream.

SSE event sequence: theme → thinking → script → comic → done | error
"""

import json
import logging

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.config import Settings
from app.dependencies import get_cached_settings
from app.schemas.common import ErrorCode
from app.schemas.script import ScriptRequest
from app.graphs.pipeline_graph import build_pipeline_graph
from app.graphs.trace_collector import stream_with_trace, GraphExecutionError
from app.services.llm_client import LLMTimeoutError, LLMApiError
from app.services.image_gen_client import ImageGenApiError

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["generate"])


def _sse_event(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/generate")
async def generate_endpoint(
    request: ScriptRequest = ScriptRequest(),
    settings: Settings = Depends(get_cached_settings),
) -> StreamingResponse:
    """Unified pipeline: OK gesture → script + comic generation via SSE."""

    async def event_generator():
        graph = build_pipeline_graph()
        captured = request.captured_image or ""
        inputs = {
            "trigger": "ok_gesture",
            "captured_image": captured,
            "reference_image": captured,
            "theme_id": request.theme_id or "",
        }

        try:
            async for data, mode in stream_with_trace(
                graph, inputs, settings, flow_type="pipeline"
            ):
                # stream_with_trace yields (payload, mode_name) tuples
                if mode == "custom" and isinstance(data, dict):
                    event_type = data.get("event", "")
                    if event_type in ("theme", "thinking", "script"):
                        yield _sse_event(event_type, {k: v for k, v in data.items() if k != "event"})

                elif mode == "updates" and isinstance(data, dict):
                    # Emit comic event from save_node output
                    if "save_node" in data:
                        save_output = data["save_node"]
                        yield _sse_event("comic", {
                            "comic_url": save_output.get("comic_url", ""),
                            "thumbnail_url": save_output.get("thumbnail_url", ""),
                            "history_id": save_output.get("history_id", ""),
                        })

            yield _sse_event("done", {})

        except GraphExecutionError as exc:
            original = exc.original_error
            if isinstance(original, (LLMTimeoutError, LLMApiError)):
                yield _sse_event("error", {
                    "code": ErrorCode.SCRIPT_LLM_FAILED,
                    "message": "LLM error",
                })
            elif isinstance(original, ImageGenApiError):
                yield _sse_event("error", {
                    "code": ErrorCode.IMAGE_GEN_FAILED,
                    "message": "Image generation error",
                })
            else:
                logger.error("Pipeline error: %s", original)
                yield _sse_event("error", {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Internal error",
                })
        except Exception as exc:
            logger.error("Unexpected pipeline error: %s", exc)
            yield _sse_event("error", {
                "code": ErrorCode.INTERNAL_ERROR,
                "message": "Internal error",
            })

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
