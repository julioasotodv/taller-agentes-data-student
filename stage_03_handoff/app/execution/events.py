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
    "assistant_message",
    "turn_completed",
]


class ExecutionEvent(BaseModel):
    """Registro de ejecución independiente del historial que recibe el LLM."""

    id: str = Field(default_factory=lambda: uuid4().hex)
    invocation_id: str
    author: str
    event_type: EventType
    content: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


def new_invocation_id() -> str:
    return uuid4().hex
