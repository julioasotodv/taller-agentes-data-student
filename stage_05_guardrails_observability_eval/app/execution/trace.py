from contextvars import ContextVar, Token
from datetime import datetime, timezone
import json
from pathlib import Path
from uuid import uuid4

from .events import ExecutionEvent

DEBUG_TRACE_PATH = Path(__file__).resolve().parents[2] / "data" / "debug_trace.jsonl"


_current_events: ContextVar[list[ExecutionEvent] | None] = ContextVar(
    "current_delegation_events",
    default=None,
)
_current_invocation_id: ContextVar[str | None] = ContextVar(
    "current_invocation_id",
    default=None,
)


async def get_agent_system_prompt(
    agent: object,
    prompt: str | None = None,
    history: list | None = None,
) -> list:
    """Obtiene las instrucciones estáticas y dinámicas de un agente.

    Pydantic AI expone las partes dinámicas mediante ``system_prompt_parts``;
    las instrucciones estáticas se mantienen en la configuración del agente.
    Las combinamos para que la traza represente el prompt de sistema efectivo.
    """
    parts = []
    for instruction in getattr(agent, "_instructions", []):
        value = getattr(instruction, "instruction", instruction)
        if callable(value):
            value = await value()
        parts.append(value)

    system_prompt_parts = getattr(agent, "system_prompt_parts", None)
    if system_prompt_parts is not None:
        dynamic_parts = await system_prompt_parts(
            message_history=history or [],
            prompt=prompt,
        )
        parts.extend(dynamic_parts)
    return parts


def start_trace(invocation_id: str) -> Token:
    _current_invocation_id.set(invocation_id)
    return _current_events.set([])


def finish_trace(token: Token) -> list[ExecutionEvent]:
    events = _current_events.get() or []
    _current_events.reset(token)
    _finalise_events(events)
    _write_events(events)
    return events


def record_event(event: ExecutionEvent) -> None:
    events = _current_events.get()
    if events is not None:
        events.append(event)


_SPAN_STARTS = {
    "agent_started": "agent",
    "llm_request": "llm",
    "tool_started": "tool",
    "guardrail_started": "guardrail",
}
_SPAN_ENDS = {
    "agent_completed": "agent",
    "agent_failed": "agent",
    "llm_response": "llm",
    "tool_completed": "tool",
    "tool_failed": "tool",
    "guardrail_decision": "guardrail",
}


def _span_key(event: ExecutionEvent, family: str) -> str:
    if family == "tool":
        return f"{family}:{event.author}:{event.metadata.get('call_number', 0)}"
    return f"{family}:{event.author}"


def _event_status(event: ExecutionEvent) -> str:
    if event.event_type in _SPAN_STARTS:
        return "running"
    if event.event_type in {"agent_failed", "tool_failed"}:
        return "failed"
    if event.event_type == "guardrail_decision":
        return "completed" if event.metadata.get("allow") else "blocked"
    return "completed"


def _finalise_events(events: list[ExecutionEvent]) -> None:
    """Añade secuencia, jerarquía y correlación de inicio/fin a los eventos."""
    open_spans: dict[str, list[tuple[ExecutionEvent, str]]] = {}
    active_spans: list[tuple[ExecutionEvent, str]] = []

    for sequence, event in enumerate(events, start=1):
        event.sequence = sequence
        event.status = _event_status(event)

        start_family = _SPAN_STARTS.get(event.event_type)
        if start_family:
            span_id = uuid4().hex
            event.span_id = span_id
            event.parent_id = active_spans[-1][1] if active_spans else None
            open_spans.setdefault(_span_key(event, start_family), []).append((event, span_id))
            active_spans.append((event, span_id))
            continue

        end_family = _SPAN_ENDS.get(event.event_type)
        if end_family:
            key = _span_key(event, end_family)
            candidates = open_spans.get(key, [])
            if candidates:
                start_event, span_id = candidates.pop()
                event.span_id = span_id
                event.parent_id = start_event.parent_id
                start_event.status = event.status
                start_event.finished_at = event.created_at
                event.finished_at = event.created_at
                duration = max(
                    0.0,
                    (event.created_at - start_event.created_at).total_seconds() * 1000,
                )
                start_event.duration_ms = duration
                event.duration_ms = duration
                for index in range(len(active_spans) - 1, -1, -1):
                    if active_spans[index][1] == span_id:
                        active_spans.pop(index)
                        break

    for event in events:
        if event.status == "running":
            event.status = "failed" if event.event_type.endswith("failed") else "completed"


def _write_events(events: list[ExecutionEvent]) -> None:
    if not events:
        return
    DEBUG_TRACE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with DEBUG_TRACE_PATH.open("a", encoding="utf-8") as trace_file:
        for event in events:
            trace_file.write(
                json.dumps(event.model_dump(mode="json"), ensure_ascii=False) + "\n"
            )


def record_llm_request(
    agent: str,
    prompt: str,
    history: list | None = None,
    system_prompt: list | None = None,
    metadata: dict | None = None,
) -> None:
    """Registra el prompt y el contexto enviados a una llamada de modelo."""
    invocation_id = _current_invocation_id.get()
    if invocation_id is None:
        return
    serialised_history = []
    for message in history or []:
        if hasattr(message, "model_dump"):
            serialised_history.append(message.model_dump(mode="json"))
        else:
            serialised_history.append(str(message))
    serialised_system_prompt = []
    for part in system_prompt or []:
        if hasattr(part, "model_dump"):
            serialised_system_prompt.append(part.model_dump(mode="json"))
        else:
            serialised_system_prompt.append(str(part))
    record_event(
        ExecutionEvent(
            invocation_id=invocation_id,
            author=agent,
            event_type="llm_request",
            metadata={
                "agent": agent,
                "prompt": prompt,
                "system_prompt": serialised_system_prompt,
                "history": serialised_history,
                **(metadata or {}),
            },
        )
    )


def record_llm_response(agent: str, result: object) -> None:
    """Registra la salida y los metadatos de una respuesta de modelo."""
    invocation_id = _current_invocation_id.get()
    if invocation_id is None:
        return
    usage = None
    if hasattr(result, "usage"):
        try:
            usage_value = result.usage
            usage = (
                usage_value.model_dump(mode="json")
                if hasattr(usage_value, "model_dump")
                else str(usage_value)
            )
        except Exception as exc:  # pragma: no cover - depende del proveedor
            usage = {"error": str(exc)}
    output = getattr(result, "output", None)
    if hasattr(output, "model_dump"):
        output = output.model_dump(mode="json")
    elif output is not None and not isinstance(output, (str, int, float, bool, list, dict)):
        output = str(output)
    response = getattr(result, "response", None)
    model_name = getattr(response, "model_name", None)
    record_event(
        ExecutionEvent(
            invocation_id=invocation_id,
            author=agent,
            event_type="llm_response",
            metadata={
                "agent": agent,
                "model_name": model_name,
                "output": output,
                "usage": usage,
            },
        )
    )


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
