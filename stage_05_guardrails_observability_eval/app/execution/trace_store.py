"""Consulta local de trazas JSONL agrupadas por invocación."""

from __future__ import annotations

import json
from pathlib import Path


TRACE_PATH = Path(__file__).resolve().parents[2] / "data" / "debug_trace.jsonl"


def _read_events() -> list[dict]:
    if not TRACE_PATH.exists():
        return []
    events = []
    for line in TRACE_PATH.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return events


def list_traces(user_key: str | None = None) -> list[dict]:
    traces: dict[str, list[dict]] = {}
    for event in _read_events():
        invocation_id = event.get("invocation_id")
        if not invocation_id:
            continue
        traces.setdefault(invocation_id, []).append(event)

    summaries = []
    for invocation_id, events in traces.items():
        user_event = next(
            (event for event in events if event["event_type"] == "user_message"),
            {},
        )
        metadata = user_event.get("metadata", {})
        if user_key is not None and metadata.get("user_key") != user_key:
            continue
        decision = next(
            (
                event
                for event in events
                if event["event_type"] == "guardrail_decision"
            ),
            {},
        )
        summaries.append(
            {
                "invocation_id": invocation_id,
                "conversation_id": metadata.get("conversation_id"),
                "input": user_event.get("content"),
                "status": "blocked"
                if decision.get("metadata", {}).get("allow") is False
                else "completed",
                "final_agent": next(
                    (
                        event["author"]
                        for event in reversed(events)
                        if event["event_type"] == "assistant_message"
                    ),
                    None,
                ),
                "event_count": len(events),
                "created_at": user_event.get("created_at"),
            }
        )
    # Orden conversacional: del turno más antiguo al más reciente.
    return summaries


def get_trace(invocation_id: str, user_key: str | None = None) -> dict | None:
    events = [
        event
        for event in _read_events()
        if event.get("invocation_id") == invocation_id
    ]
    if not events:
        return None
    user_event = next(
        (event for event in events if event["event_type"] == "user_message"),
        {},
    )
    if user_key is not None and user_event.get("metadata", {}).get("user_key") != user_key:
        return None
    return {
        "invocation_id": invocation_id,
        "conversation_id": user_event.get("metadata", {}).get("conversation_id"),
        "events": events,
    }
