from pydantic import BaseModel, Field
from pydantic_ai import Agent, RunContext, UsageLimits
from pydantic_ai.capabilities import ReinjectSystemPrompt

from .joke_agent import JokeOutput, joke_agent
from .model import build_model
from ..execution.trace import record_delegation, record_specialist_result


class OrchestratorOutput(BaseModel):
    """Respuesta final del orquestador cuando no necesita un handoff."""

    answer: str = Field(description="Respuesta final en español para el usuario.")


class DataHandoff(BaseModel):
    """Resultado interno que indica que la petición debe pasar a data_agent."""

    request: str = Field(description="Petición completa para el agente de datos.")


def handoff_to_data_agent(request: str) -> DataHandoff:
    """Entrega la petición al agente de datos y termina el run actual."""
    return DataHandoff(request=request)


ORCHESTRATOR_USAGE_LIMITS = UsageLimits(request_limit=10, tool_calls_limit=3)
JOKE_AGENT_USAGE_LIMITS = UsageLimits(request_limit=8, tool_calls_limit=2)


agent = Agent(
    build_model(),
    name="orchestrator",
    output_type=[handoff_to_data_agent, OrchestratorOutput],
    instructions=(
        "Eres el orquestador de un asistente conversacional amable y claro. "
        "Responde en español salvo que el usuario utilice otro idioma. "
        "Puedes responder directamente a preguntas generales que no sean "
        "especializadas en datos. "
        "Si la petición trata sobre el mundo de los datos, selecciona "
        "handoff_to_data_agent y no intentes responder tú. "
        "Cuando el usuario pida un chiste, utiliza siempre la herramienta "
        "ask_joke_specialist y usa el resultado del especialista en tu respuesta. "
        "Si no sabes algo, dilo explícitamente y no inventes información."
    ),
)


@agent.tool
async def ask_joke_specialist(ctx: RunContext, topic: str) -> JokeOutput:
    """Pide al especialista un chiste breve y limpio sobre el tema indicado."""
    record_delegation("joke_agent", topic)
    result = await joke_agent.run(
        f"Cuenta un chiste breve y limpio sobre este tema: {topic}",
        usage=ctx.usage,
        usage_limits=JOKE_AGENT_USAGE_LIMITS,
        capabilities=[ReinjectSystemPrompt(replace_existing=True)],
    )
    record_specialist_result("joke_agent")
    return result.output
