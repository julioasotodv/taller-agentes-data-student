from typing import Literal

from pydantic import BaseModel, Field
from pydantic_ai import Agent, NativeOutput

from .model import build_model


class DataAgentOutput(BaseModel):
    """Respuesta del agente de datos y decisión opcional de devolver el control."""

    answer: str = Field(description="Respuesta en español para el usuario.")
    handoff_to: Literal["orchestrator", "none"] = Field(
        default="none",
        description="Usa orchestrator si la petición ya no trata sobre datos.",
    )


data_agent = Agent(
    build_model(),
    name="data_agent",
    output_type=NativeOutput(DataAgentOutput),
    instructions=(
        "Eres el especialista en el mundo de los datos. "
        "Atiendes preguntas generales sobre datos, análisis, métricas, "
        "bases de datos, SQL, calidad de datos, tablas y visualización. "
        "Responde directamente al usuario en español. "
        "Todavía no puedes ejecutar consultas ni acceder a ficheros: explica "
        "conceptos y razona de forma general. "
        "REGLA DE ENCAMINAMIENTO OBLIGATORIA: si la petición no está relacionada "
        "con datos, análisis, bases de datos, SQL, métricas o visualización, "
        "DEBES devolver el control al orquestador usando handoff_to='orchestrator'. "
        "Esto incluye chistes, saludos, conversación general, escritura creativa, "
        "preguntas sobre otros temas y cualquier solicitud que no sea de datos. "
        "En esos casos no respondas a la petición, no inventes una respuesta y "
        "deja answer vacío. Solo puedes responder directamente cuando la petición "
        "pertenezca al dominio de datos, aunque sea conceptual y no requiera el CSV."
    ),
)
