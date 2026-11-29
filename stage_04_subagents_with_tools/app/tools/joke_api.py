"""Cliente HTTP mínimo para obtener chistes aleatorios de JokeAPI."""

from __future__ import annotations

import html

import httpx
from pydantic import BaseModel

from ..config import INSECURE_SSL
from ..execution.trace import record_tool_event

JOKE_API_URL = "https://v2.jokeapi.dev/joke/Any"


class JokeApiResult(BaseModel):
    """Chiste recibido de JokeAPI antes de su traducción por el agente."""

    joke_type: str
    text: str
    source: str = "JokeAPI"


async def fetch_random_joke() -> JokeApiResult:
    """Obtiene un chiste aleatorio seguro de JokeAPI."""
    record_tool_event("fetch_random_joke", "tool_started", {"source": "JokeAPI"})
    try:
        async with httpx.AsyncClient(timeout=10.0, verify=not INSECURE_SSL) as client:
            last_error = "JokeAPI no ha devuelto un chiste seguro."
            for _ in range(5):
                response = await client.get(
                    JOKE_API_URL,
                    params={
                        "type": "single,twopart",
                        "safe-mode": "",
                        "blacklistFlags": "nsfw,religious,political,racist,sexist,explicit",
                    },
                )
                response.raise_for_status()
                payload = response.json()

                if payload.get("error"):
                    raise RuntimeError("JokeAPI ha devuelto un error.")
                if payload.get("safe") is False or any(payload.get("flags", {}).values()):
                    last_error = "JokeAPI ha devuelto un chiste con contenido no permitido."
                    continue

                joke_type = payload.get("type")
                if joke_type == "single" and isinstance(payload.get("joke"), str):
                    text = payload["joke"]
                elif (
                    joke_type == "twopart"
                    and isinstance(payload.get("setup"), str)
                    and isinstance(payload.get("delivery"), str)
                ):
                    text = f"{payload['setup']}\n{payload['delivery']}"
                else:
                    raise RuntimeError("La respuesta de JokeAPI no tiene un formato reconocido.")

                result = JokeApiResult(joke_type=joke_type, text=html.unescape(text))
                record_tool_event(
                    "fetch_random_joke",
                    "tool_completed",
                    {"joke_type": result.joke_type, "source": result.source},
                )
                return result
            raise RuntimeError(last_error)
    except Exception as exc:
        record_tool_event("fetch_random_joke", "tool_failed", content=str(exc))
        raise
