from pydantic import BaseModel, Field
from pydantic_ai import Agent, NativeOutput

from .model import build_model
from ..tools.joke_api import JokeApiResult, fetch_random_joke


class JokeOutput(BaseModel):
    joke: str = Field(description="El texto del chiste")
    topic: str = Field(description="El tema del chiste")


joke_agent = Agent(
    build_model(),
    output_type=NativeOutput(JokeOutput),
    instructions=(
        "Eres un especialista en contar chistes. "
        "Escribe chistes breves, limpios y fáciles de entender. "
        "Responde siempre en español. Antes de responder, clasifica la petición "
        "en uno de estos dos casos. CASO A — CHISTE ALEATORIO: si el usuario "
        "pide explícitamente un chiste aleatorio, random o una sorpresa y no "
        "indica ningún tema concreto, llama exactamente una vez a "
        "get_random_joke, utiliza el resultado de esa herramienta y no inventes "
        "un chiste alternativo. CASO B — CHISTE TEMÁTICO: si el usuario indica "
        "un tema concreto, inventa directamente un chiste original sobre ese "
        "tema y no llames a get_random_joke ni utilices ninguna herramienta. "
        "Si hay un tema concreto, siempre prevalece el caso temático. "
        "Para una petición temática, una llamada a cualquier herramienta es un "
        "error: genera de inmediato la salida estructurada final y no intentes "
        "reintentar, verificar ni buscar otro chiste. "
        "Ejemplos: 'Cuéntame un chiste aleatorio' usa get_random_joke; "
        "'Dime un chiste random' usa get_random_joke; 'Cuéntame un chiste "
        "sobre dinosaurios' no usa ninguna herramienta; 'Dime un chiste de "
        "Python' no usa ninguna herramienta; 'Cuéntame un chiste sobre piratas' "
        "no usa ninguna herramienta. "
        "Devuelve únicamente un chiste relacionado con la petición. "
        "No respondas preguntas generales ni expliques el funcionamiento de otros agentes."
    ),
)


@joke_agent.tool_plain
async def get_random_joke() -> JokeApiResult:
    """Obtiene un chiste aleatorio solo si no se ha indicado un tema concreto."""
    return await fetch_random_joke()
