import json
from dataclasses import dataclass
from typing import Any

from pydantic_ai.messages import ModelMessage, ModelMessagesTypeAdapter

from .events import ExecutionEvent


@dataclass(frozen=True)
class ContextProjection:
    """Las dos vistas de contexto que necesita la aplicación."""

    model_history: list[ModelMessage]
    execution_events: list[ExecutionEvent]


def project_context(
    history_json: str | None,
    events: list[ExecutionEvent],
) -> ContextProjection:
    """Construye el contexto del agente sin convertir eventos arbitrarios en mensajes.

    `model_history` conserva únicamente mensajes válidos para Pydantic AI. Los
    eventos de ejecución mantienen procedencia, handoffs y metadatos fuera del
    prompt hasta que un agente los necesite explícitamente.
    """

    # TODO del taller:
    # reconstruye únicamente ModelMessage para el modelo y conserva los
    # ExecutionEvent fuera del historial conversacional.
    raise NotImplementedError("Ejercicio pendiente: implementar project_context")


def relevant_agent_events(
    events: list[ExecutionEvent],
    agent_name: str,
) -> list[ExecutionEvent]:
    """Filtra los eventos propios de un agente para una futura proyección de handoff."""

    return [
        event
        for event in events
        if event.author in {"user", agent_name} or event.event_type == "delegation"
    ]


def event_context_dict(event: ExecutionEvent) -> dict[str, Any]:
    """Devuelve una forma serializable para UI, logs o un futuro contexto explícito."""

    return event.model_dump(mode="json")
