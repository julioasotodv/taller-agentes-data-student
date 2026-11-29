from datetime import datetime, timezone
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field


EventType = Literal[
    "user_message",
    "agent_started",
    "agent_completed",
    "agent_failed",
    "delegation",
    "handoff",
    "specialist_result",
    "tool_started",
    "tool_completed",
    "tool_failed",
    "assistant_message",
    "turn_completed",
    "guardrail_started",
    "guardrail_decision",
    "llm_request",
    "llm_response",
]


class ExecutionEvent(BaseModel):
    """Evento de ejecución enriquecido para inspección y correlación."""

    id: str = Field(default_factory=lambda: uuid4().hex)
    invocation_id: str
    author: str
    event_type: EventType
    content: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    sequence: int = 0
    parent_id: str | None = None
    span_id: str | None = None
    status: str | None = None
    finished_at: datetime | None = None
    duration_ms: float | None = None


def new_invocation_id() -> str:
    return uuid4().hex
