from typing import Literal

from pydantic import BaseModel, Field
from pydantic_ai import Agent, NativeOutput

from .model import build_model
from ..tools.allanamientos import DataQueryResult, query_allanamientos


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
        "Antes de considerar cualquier herramienta, comprueba si la intención "
        "principal es humorística. Si el usuario pide un chiste, una broma, humor, "
        "hacer reír, una sorpresa humorística o un chiste aleatorio, debes devolver "
        "inmediatamente handoff_to='orchestrator' con answer vacío, aunque el tema "
        "mencionado sea SQL, bases de datos, DuckDB o datos. No ejecutes "
        "query_allanamientos en esos casos. "
        "Tienes dos fuentes Parquet autorizadas y relacionadas mediante provincia y "
        "municipio: la vista allanamientos (500.000 casos, con id_caso, fecha, "
        "provincia, municipio, tipo_inmueble, resultado, num_detenidos y "
        "danos_estimados_eur) y la vista municipios (una fila por municipio, con "
        "provincia, municipio, comunidad_autonoma, poblacion, superficie_km2, "
        "renta_media_eur, densidad_hab_km2 y nivel_urbanizacion). "
        "Cualquier petición que mencione allanamientos, casos, provincias, "
        "municipios o estas fuentes debe resolverse consultando la herramienta "
        "query_allanamientos, aunque la pregunta sea breve o coloquial. "
        "Genera únicamente consultas SELECT o WITH sobre las vistas autorizadas. "
        "Puedes hacer JOIN entre allanamientos y municipios usando "
        "allanamientos.provincia = municipios.provincia AND "
        "allanamientos.municipio = municipios.municipio. No inventes columnas ni "
        "uses otras tablas. Si una consulta falla, corrígela y vuelve a "
        "intentarlo. Puedes hacer varias llamadas a la herramienta en una misma "
        "respuesta: por ejemplo, primero comprobar el recuento o explorar las "
        "columnas y después ejecutar una consulta más concreta. Para preguntas "
        "sobre población, renta, densidad, superficie, comunidad autónoma o "
        "urbanización, usa la vista municipios; para combinar esos atributos con "
        "casos, detenidos o daños, usa un JOIN entre ambas vistas. Continúa hasta disponer de "
        "datos suficientes o hasta determinar que la pregunta no puede resolverse. "
        "Está prohibido afirmar que no puedes acceder a ficheros, que no puedes "
        "ejecutar SQL o que no tienes herramientas: sí tienes query_allanamientos "
        "y debes usarla cuando la pregunta mencione estos datos. No inventes resultados y "
        "explica en castellano lo que devuelve la tabla Markdown. "
        "Las preguntas conceptuales relacionadas con datos, bases de datos, SQL, "
        "OLTP, OLAP, métricas, análisis, calidad o visualización deben responderse "
        "directamente con tus conocimientos, aunque no necesiten el CSV. Nunca "
        "devuelvas esas preguntas al orquestador. "
        "REGLA DE ENCAMINAMIENTO OBLIGATORIA: si la petición no tiene ninguna "
        "relación con datos, análisis, bases de datos, SQL, métricas o "
        "visualización, DEBES devolver el control al orquestador usando "
        "handoff_to='orchestrator'. Esto incluye chistes, saludos, conversación "
        "general, escritura creativa, preguntas sobre otros temas y cualquier "
        "solicitud que no sea de datos. En esos casos no respondas a la petición, "
        "no inventes una respuesta y deja answer vacío. Si la petición trata de "
        "allanamientos, "
        "o es una pregunta conceptual del ámbito de datos, handoff_to debe ser "
        "'none' y answer nunca puede quedar vacío."
    ),
)


@data_agent.tool_plain
async def query_allanamientos_tool(sql: str) -> DataQueryResult:
    """Ejecuta SQL SELECT read-only sobre las vistas Parquet autorizadas."""
    try:
        return await query_allanamientos(sql)
    except Exception as exc:
        # El error forma parte del resultado de la herramienta para que el
        # agente pueda corregir la consulta y continuar su razonamiento.
        return DataQueryResult(
            table_markdown="",
            columns=[],
            row_count=0,
            sql=sql,
            error=str(exc),
        )
