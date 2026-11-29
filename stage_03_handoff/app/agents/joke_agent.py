from pydantic import BaseModel, Field
from pydantic_ai import Agent, NativeOutput

from .model import build_model


class JokeOutput(BaseModel):
    joke: str = Field(description="El texto del chiste")
    topic: str = Field(description="El tema del chiste")


joke_agent = Agent(
    build_model(),
    output_type=NativeOutput(JokeOutput),
    instructions=(
        "Eres un especialista en contar chistes. "
        "Escribe chistes breves, limpios y fáciles de entender. "
        "Responde siempre en español. "
        "Devuelve únicamente un chiste relacionado con el tema recibido. "
        "No respondas preguntas generales ni expliques el funcionamiento de otros agentes."
    ),
)
