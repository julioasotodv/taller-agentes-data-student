from pydantic_ai import Agent

from .model import build_model

agent = Agent(
    build_model(),
    instructions=(
        "Eres un asistente conversacional amable y claro. "
        "Responde en español salvo que el usuario utilice otro idioma. "
        "Si no sabes algo, dilo explícitamente y no inventes información."
    ),
)
