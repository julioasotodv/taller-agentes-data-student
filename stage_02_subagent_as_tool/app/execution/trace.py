from contextvars import ContextVar, Token
from typing import TypedDict


class DelegationEvent(TypedDict):
    type: str
    specialist: str
    topic: str


_current_events: ContextVar[list[DelegationEvent] | None] = ContextVar(
    "current_delegation_events",
    default=None,
)


def start_trace() -> Token:
    return _current_events.set([])


def finish_trace(token: Token) -> list[DelegationEvent]:
    events = _current_events.get() or []
    _current_events.reset(token)
    return events


def record_delegation(specialist: str, topic: str) -> None:
    events = _current_events.get()
    if events is not None:
        events.append(
            {
                "type": "delegation",
                "specialist": specialist,
                "topic": topic,
            }
        )
