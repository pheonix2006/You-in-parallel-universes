"""Trace query endpoints -- using new TraceStore."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from app.schemas.common import ApiResponse
from app.config import get_settings, Settings
from app.graphs.trace_store import TraceStore

router = APIRouter(prefix="/api", tags=["traces"])


def _sanitize_for_display(data: dict, max_len: int = 500) -> dict:
    """Sanitize trace data for API display — truncate large fields."""
    if not data:
        return data
    result = {}
    for k, v in data.items():
        if isinstance(v, str) and len(v) > max_len:
            result[k] = f"<{len(v)} chars>"
        elif isinstance(v, dict):
            result[k] = _sanitize_for_display(v, max_len)
        elif isinstance(v, list):
            result[k] = [_sanitize_for_display(i, max_len) if isinstance(i, dict) else i for i in v]
        else:
            result[k] = v
    return result


@router.get("/traces")
async def list_traces(
    date: str | None = Query(None, description="Date YYYY-MM-DD, defaults to today"),
    limit: int = Query(20, ge=1, le=100, description="Number of records to return"),
    flow_type: str | None = Query(None, description="Filter by flow type: script | comic"),
    status: str | None = Query(None, description="Filter by status: success | failed"),
    settings: Settings = Depends(get_settings),
):
    """Query trace records (debug), supports flow_type/status filtering."""
    if not settings.trace_enabled:
        return ApiResponse(code=0, message="trace disabled", data={"traces": [], "date": date or ""})

    date_str = date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    store = TraceStore(settings.trace_dir, settings.trace_retention_days)
    traces = store.query(date=date_str, limit=limit, flow_type=flow_type, status=status)
    trace_dicts = [_sanitize_for_display(t.model_dump()) for t in traces]
    return ApiResponse(code=0, message="success", data={"traces": trace_dicts, "date": date_str})


@router.get("/traces/{trace_id}")
async def get_trace(
    trace_id: str,
    settings: Settings = Depends(get_settings),
):
    """Query a single trace by trace_id."""
    if not settings.trace_enabled:
        return ApiResponse(code=0, message="trace disabled", data=None)

    store = TraceStore(settings.trace_dir, settings.trace_retention_days)
    trace = store.get_by_trace_id(trace_id)
    if trace is None:
        return ApiResponse(code=40001, message="trace not found", data=None)
    return ApiResponse(code=0, message="success", data=_sanitize_for_display(trace.model_dump()))
