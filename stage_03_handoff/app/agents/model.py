import httpx2
from pydantic_ai.models.google import GoogleModel
from pydantic_ai.providers.google import GoogleProvider

from ..config import INSECURE_SSL, MODEL_NAME


def build_model():
    """Construye el modelo configurado para Gemini u OpenAI."""
    if ":" not in MODEL_NAME:
        return MODEL_NAME
    provider_name, model_name = MODEL_NAME.split(":", maxsplit=1)
    if provider_name != "google" or not INSECURE_SSL:
        return MODEL_NAME

    # Desarrollo: permite trabajar detrás del proxy corporativo con certificado
    # interno no incluido en el almacén de confianza local.
    http_client = httpx2.AsyncClient(verify=False, timeout=1200.0)
    provider = GoogleProvider(http_client=http_client)
    return GoogleModel(model_name, provider=provider)
