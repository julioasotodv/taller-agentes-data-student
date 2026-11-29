from contextvars import ContextVar, Token
from .events import ExecutionEvent


_current_events: ContextVar[list[ExecutionEvent] | None] = ContextVar(
    "current_delegation_events",
    default=None,
)
_current_invocation_id: ContextVar[str | None] = ContextVar(
    "current_invocation_id",
    default=None,
)


def start_trace(invocation_id: str) -> Token:
    _current_invocation_id.set(invocation_id)
    return _current_events.set([])


def finish_trace(token: Token) -> list[ExecutionEvent]:
    events = _current_events.get() or []
    _current_events.reset(token)
    return events


def record_event(event: ExecutionEvent) -> None:
    events = _current_events.get()
    if events is not None:
        events.append(event)


def record_agent_event(
    agent: str,
    event_type: str,
    metadata: dict | None = None,
    content: str | None = None,
) -> None:
    invocation_id = _current_invocation_id.get()
    if invocation_id is None:
        return
    record_event(
        ExecutionEvent(
            invocation_id=invocation_id,
            author=agent,
            event_type=event_type,  # type: ignore[arg-type]
            content=content,
            metadata={"agent": agent, **(metadata or {})},
        )
    )


def record_delegation(specialist: str, topic: str) -> None:
    invocation_id = _current_invocation_id.get()
    if invocation_id is None:
        return
    record_event(
        ExecutionEvent(
            invocation_id=invocation_id,
            author="orchestrator",
            event_type="delegation",
            metadata={"specialist": specialist, "topic": topic},
        )
    )


def record_specialist_result(specialist: str) -> None:
    invocation_id = _current_invocation_id.get()
    if invocation_id is None:
        return
    record_event(
        ExecutionEvent(
            invocation_id=invocation_id,
            author=specialist,
            event_type="specialist_result",
        )
    )


def record_tool_event(
    tool: str,
    event_type: str,
    metadata: dict | None = None,
    content: str | None = None,
) -> None:
    invocation_id = _current_invocation_id.get()
    if invocation_id is None:
        return
    events = _current_events.get() or []
    call_number = sum(
        1
        for event in events
        if event.event_type == "tool_started"
    ) + (1 if event_type == "tool_started" else 0)
    record_event(
        ExecutionEvent(
            invocation_id=invocation_id,
            author=tool,
            event_type=event_type,  # type: ignore[arg-type]
            content=content,
            metadata={
                "tool": tool,
                "call_number": call_number,
                **(metadata or {}),
            },
        )
    )
