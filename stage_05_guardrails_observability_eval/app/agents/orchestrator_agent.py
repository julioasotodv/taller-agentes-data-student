from pydantic import BaseModel, Field
from pydantic_ai import Agent, RunContext, UsageLimits
from pydantic_ai.capabilities import ReinjectSystemPrompt

from .joke_agent import JokeOutput, joke_agent
from .model import build_model
from ..execution.trace import (
    record_delegation,
    record_llm_request,
    record_llm_response,
    record_specialist_result,
    get_agent_system_prompt,
)

JOKE_AGENT_USAGE_LIMITS = UsageLimits(request_limit=8, tool_calls_limit=2)


class OrchestratorOutput(BaseModel):
    """Respuesta final del orquestador cuando no necesita un especialista."""

    answer: str = Field(description="Respuesta final en español para el usuario.")


class DataHandoff(BaseModel):
    """Resultado interno que indica que la petición debe pasar al agente de datos."""

    request: str = Field(description="Petición completa que debe resolver data_agent.")


def handoff_to_data_agent(request: str) -> DataHandoff:
    """Entrega la petición al agente de datos y termina el run del orquestador."""
    return DataHandoff(request=request)


agent = Agent(
    build_model(),
    name="orchestrator",
    output_type=[handoff_to_data_agent, OrchestratorOutput],
    instructions=(
        "Eres el orquestador de un asistente conversacional amable y claro. "
        "Responde en español salvo que el usuario utilice otro idioma. "
        "Decide el destino aplicando estas reglas en este orden de prioridad. "
        "PRIMERA REGLA — HUMOR: si la intención principal es contar un chiste, "
        "hacer reír, una broma, humor, una sorpresa humorística o un chiste "
        "aleatorio, debes usar ask_joke_specialist, aunque el tema mencionado "
        "sea Python, SQL, bases de datos, DuckDB u otro tema de datos. "
        "Nunca envíes una petición humorística a data_agent ni intentes responderla "
        "directamente. "
        "SEGUNDA REGLA — DATOS: si la petición no es humorística y trata sobre "
        "allanamientos, los Parquet, municipios, DuckDB, SQL, consultas, casos, "
        "provincias, tablas, vistas, claves primarias, índices, bases de datos, "
        "OLTP, OLAP, métricas, análisis, calidad de datos o visualización, debes "
        "usar handoff_to_data_agent. Esto incluye preguntas conceptuales como "
        "'¿Qué es una clave primaria?' o '¿Qué es una vista en DuckDB?'. "
        "No intentes responderlas tú ni uses ask_joke_specialist. "
        "La salida handoff_to_data_agent termina tu ejecución y entrega la petición "
        "completa al especialista de datos. "
        "TERCERA REGLA — GENERAL: solo para peticiones que no sean humorísticas "
        "ni estén relacionadas con datos, responde mediante OrchestratorOutput. "
        "Si no sabes algo, dilo explícitamente y no inventes información."
    ),
)


@agent.tool
async def ask_joke_specialist(ctx: RunContext, topic: str) -> JokeOutput:
    """Delega cualquier petición de chiste al especialista, conservando la petición completa."""
    record_delegation("joke_agent", topic)
    normalized_topic = topic.strip().lower()
    if normalized_topic in {"general", "aleatorio", "random", "sorpresa"}:
        topic = (
            "El usuario ha pedido un chiste aleatorio o de sorpresa. "
            "Usa obligatoriamente get_random_joke para obtenerlo de JokeAPI; "
            "después traduce al castellano exactamente el resultado de la tool. "
            "No inventes ni sustituyas el chiste."
        )
    joke_prompt = f"Resuelve esta petición de chiste de forma breve, limpia y en castellano: {topic}"
    record_llm_request(
        "joke_agent",
        joke_prompt,
        system_prompt=await get_agent_system_prompt(joke_agent, joke_prompt),
    )
    result = await joke_agent.run(
        joke_prompt,
        usage=ctx.usage,
        usage_limits=JOKE_AGENT_USAGE_LIMITS,
        capabilities=[ReinjectSystemPrompt(replace_existing=True)],
    )
    record_llm_response("joke_agent", result)
    record_specialist_result("joke_agent")
    return result.output
