"""Tests for NodeRecord.input field — captures full node I/O in traces."""

from app.graphs.trace_models import NodeRecord, TraceRecord


def test_node_record_accepts_input():
    record = NodeRecord(
        name="script_node",
        input={"system_prompt": "You are...", "user_text": "Hello"},
        output={"slang": "Test", "panel_count": 4},
        reasoning_content="thinking...",
        timestamp="2026-05-12T00:00:00Z",
        duration_ms=1234.5,
    )
    assert record.input["system_prompt"] == "You are..."
    assert record.output["slang"] == "Test"


def test_node_record_input_defaults_none():
    record = NodeRecord(name="test_node")
    assert record.input is None
    assert record.output is None


def test_trace_record_serialization_with_node_input():
    record = TraceRecord(
        trace_id="t-abc123",
        flow_type="pipeline",
        nodes=[
            NodeRecord(
                name="script_node",
                input={"system_prompt": "prompt text"},
                output={"slang": "Break a leg"},
            )
        ],
        status="success",
        created_at="2026-05-12T00:00:00Z",
    )
    data = record.model_dump()
    assert data["nodes"][0]["input"]["system_prompt"] == "prompt text"
    # Round-trip
    restored = TraceRecord.model_validate(data)
    assert restored.nodes[0].input == {"system_prompt": "prompt text"}
