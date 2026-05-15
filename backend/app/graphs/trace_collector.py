"""Trace collector -- execute graph and collect per-node I/O for local storage."""

import logging
import uuid
from datetime import UTC, datetime

from langsmith import traceable

from app.graphs.trace_models import TraceRecord, NodeRecord
from app.graphs.trace_store import TraceStore

logger = logging.getLogger(__name__)


class GraphExecutionError(Exception):
    """Wraps graph execution errors with trace_id context."""

    def __init__(self, original_error: Exception, trace_id: str | None = None):
        self.original_error = original_error
        self.trace_id = trace_id
        super().__init__(str(original_error))


def _extract_trace_input(output: dict | None) -> dict | None:
    """Extract _trace_input from node output and remove it from the dict."""
    if not output or "_trace_input" not in output:
        return None
    trace_input = output.pop("_trace_input")
    return trace_input if trace_input else None


def _sanitize_for_storage(data: dict) -> dict:
    """Sanitize data for trace storage: replace base64 images with placeholder.

    Unlike the old _sanitize which truncated all strings >500 chars,
    this only targets image_base64 fields specifically.
    """
    if not data:
        return data
    result = {}
    for k, v in data.items():
        if isinstance(v, str) and v.startswith("data:image/") and len(v) > 500:
            result[k] = f"<image: {len(v)} chars>"
        elif isinstance(v, str) and len(v) > 100_000:
            # Non-image large strings (e.g. raw LLM output) — truncate for disk space
            result[k] = v[:500] + f"... <truncated, total {len(v)} chars>"
        else:
            result[k] = v
    return result


@traceable(run_type="chain", name="parallel_universes_graph")
async def invoke_with_trace(
    graph,
    inputs: dict,
    settings,
    flow_type: str = "",
    request_id: str = "",
) -> tuple[dict, str | None]:
    """Execute graph and collect per-node I/O via astream updates.

    Wrapped with @traceable so that @traceable calls inside nodes (LLMClient,
    ImageGenClient) become children of this root run in LangSmith.

    Returns: (final_state_dict, trace_id)
    Raises: GraphExecutionError on failure (wraps original error with trace_id).
    """
    trace_id = f"t-{uuid.uuid4().hex[:12]}" if settings.trace_enabled else None
    records = []
    config = {
        "configurable": {"settings": settings},
        "run_name": f"{flow_type}_flow",
        "metadata": {
            "trace_id": trace_id,
            "flow_type": flow_type,
            "request_id": request_id,
        },
    }

    final_state = dict(inputs)
    node_start = datetime.now(UTC)
    try:
        async for chunk in graph.astream(
            inputs,
            config=config,
            stream_mode="updates",
        ):
            for node_name, output in chunk.items():
                now = datetime.now(UTC)
                duration = (now - node_start).total_seconds() * 1000
                node_start = now

                # Extract _trace_input (node-level actual inputs) before sanitizing
                trace_input = _extract_trace_input(output)
                reasoning = output.pop("reasoning_content", None) if output else None
                sanitized_output = _sanitize_for_storage(output) if output else None

                records.append(
                    NodeRecord(
                        name=node_name,
                        input=_sanitize_for_storage(trace_input) if trace_input else None,
                        output=sanitized_output,
                        reasoning_content=reasoning,
                        timestamp=now.isoformat(),
                        duration_ms=round(duration, 1),
                    )
                )
                if output:
                    final_state.update(output)

        status = "success"
    except Exception as exc:
        status = "failed"
        logger.error("Graph execution failed: %s", exc)
        raise GraphExecutionError(exc, trace_id) from exc
    finally:
        if settings.trace_enabled and trace_id:
            try:
                store = TraceStore(settings.trace_dir, settings.trace_retention_days)
                store.save(
                    TraceRecord(
                        trace_id=trace_id,
                        flow_type=flow_type,
                        request_id=request_id,
                        nodes=records,
                        status=status,
                        created_at=datetime.now(UTC).isoformat(),
                    )
                )
            except Exception:
                logger.warning("Failed to save trace", exc_info=True)

    return final_state, trace_id


@traceable(run_type="chain", name="parallel_universes_pipeline_stream")
async def stream_with_trace(
    graph,
    inputs: dict,
    settings,
    flow_type: str = "",
    request_id: str = "",
):
    """Execute graph with streaming and trace collection.

    Yields (chunk_data, stream_mode) tuples for each event.
    Saves TraceRecord on completion/failure.

    Usage:
        async for data, mode in stream_with_trace(graph, inputs, settings):
            if mode == "custom":
                # data is a custom event dict from get_stream_writer()
            elif mode == "updates":
                # data is {node_name: output_dict}
    """
    trace_id = f"t-{uuid.uuid4().hex[:12]}" if settings.trace_enabled else None
    records = []
    config = {
        "configurable": {"settings": settings},
        "run_name": f"{flow_type}_flow",
        "metadata": {
            "trace_id": trace_id,
            "flow_type": flow_type,
            "request_id": request_id,
        },
    }

    final_state = dict(inputs)
    status = "success"
    node_start = datetime.now(UTC)

    try:
        async for chunk in graph.astream(
            inputs,
            config=config,
            stream_mode=["updates", "custom"],
        ):
            # LangGraph multi-mode yields (mode_name, payload) tuples
            if not isinstance(chunk, tuple) or len(chunk) != 2:
                continue
            mode, data = chunk

            if mode == "updates" and isinstance(data, dict):
                for node_name, output in data.items():
                    now = datetime.now(UTC)
                    duration = (now - node_start).total_seconds() * 1000
                    node_start = now

                    # Extract _trace_input (node-level actual inputs) before sanitizing
                    trace_input = _extract_trace_input(output)
                    reasoning = output.pop("reasoning_content", None) if output else None
                    sanitized_output = _sanitize_for_storage(output) if output else None

                    records.append(
                        NodeRecord(
                            name=node_name,
                            input=_sanitize_for_storage(trace_input) if trace_input else None,
                            output=sanitized_output,
                            reasoning_content=reasoning,
                            timestamp=now.isoformat(),
                            duration_ms=round(duration, 1),
                        )
                    )
                    if output:
                        final_state.update(output)

            yield (data, mode)

    except Exception as exc:
        status = "failed"
        logger.error("Pipeline execution failed: %s", exc)
        raise GraphExecutionError(exc, trace_id) from exc
    finally:
        if settings.trace_enabled and trace_id:
            try:
                store = TraceStore(settings.trace_dir, settings.trace_retention_days)
                store.save(
                    TraceRecord(
                        trace_id=trace_id,
                        flow_type=flow_type,
                        request_id=request_id,
                        nodes=records,
                        status=status,
                        created_at=datetime.now(UTC).isoformat(),
                    )
                )
            except Exception:
                logger.warning("Failed to save stream trace", exc_info=True)
