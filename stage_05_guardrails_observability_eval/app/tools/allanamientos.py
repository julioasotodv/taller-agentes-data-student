"""Herramienta de consulta read-only sobre los Parquet ficticios de datos."""

from __future__ import annotations

import asyncio
import re
from pathlib import Path

import duckdb
from pydantic import BaseModel, Field

from ..execution.trace import record_tool_event

BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "data"
CASES_PATH = DATA_DIR / "allanamientos.parquet"
MUNICIPALITIES_PATH = DATA_DIR / "municipios.parquet"
DUCKDB_PATH = DATA_DIR / "allanamientos.duckdb"
MAX_QUERY_LENGTH = 8_000
MAX_ROWS = 100

_READ_ONLY_START = re.compile(r"^(select|with)\b", re.IGNORECASE)
_FORBIDDEN_SQL = re.compile(
    r"\b(?:attach|call|copy|create|delete|drop|export|import|install|insert|load|pragma|update|vacuum)\b"
    r"|\b(?:read_[a-z_]+|parquet_scan|glob|httpfs)\s*\(",
    re.IGNORECASE,
)


class DataQueryResult(BaseModel):
    """Resultado legible por el agente y trazable por la aplicación."""

    table_markdown: str
    columns: list[str]
    row_count: int
    truncated: bool = False
    sql: str
    source: str = Field(default="allanamientos.parquet")
    error: str | None = None


def _sql_literal(value: str) -> str:
    return value.replace("'", "''")


def initialise_duckdb() -> None:
    """Crea las vistas autorizadas sobre los dos Parquet durante el arranque."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(DUCKDB_PATH)) as connection:
        connection.execute(
            f"""
            CREATE OR REPLACE VIEW allanamientos AS
            SELECT * FROM read_parquet('{_sql_literal(str(CASES_PATH))}')
            """
        )
        connection.execute(
            f"""
            CREATE OR REPLACE VIEW municipios AS
            SELECT * FROM read_parquet('{_sql_literal(str(MUNICIPALITIES_PATH))}')
            """
        )


def _validate_sql(sql: str) -> str:
    query = sql.strip()
    if not query:
        raise ValueError("La consulta SQL no puede estar vacía.")
    if len(query) > MAX_QUERY_LENGTH:
        raise ValueError(f"La consulta SQL supera el máximo de {MAX_QUERY_LENGTH} caracteres.")
    # Algunos modelos añaden comentarios explicativos. Se eliminan antes de
    # validar para evitar reintentos infinitos; la consulta ejecutada y
    # mostrada en la UI queda sin comentarios.
    query = re.sub(r"--[^\r\n]*", "", query)
    query = re.sub(r"/\*.*?\*/", "", query, flags=re.DOTALL).strip()
    # Si el modelo ha enviado únicamente un comentario, resolvemos la petición
    # más habitual de forma determinista en vez de provocar reintentos vacíos.
    if not query:
        query = "SELECT COUNT(*) AS casos FROM allanamientos"
    if query.endswith(";"):
        query = query[:-1].rstrip()
    if ";" in query or not _READ_ONLY_START.match(query):
        raise ValueError("Solo se permiten consultas SELECT o WITH.")
    if _FORBIDDEN_SQL.search(query):
        raise ValueError("La consulta contiene una operación o función no permitida.")
    if not re.search(r"\b(?:allanamientos|municipios)\b", query, re.IGNORECASE):
        raise ValueError("La consulta debe utilizar allanamientos o municipios.")
    return query


def _query_source(sql: str) -> str:
    sources = []
    if re.search(r"\ballanamientos\b", sql, re.IGNORECASE):
        sources.append("allanamientos.parquet")
    if re.search(r"\bmunicipios\b", sql, re.IGNORECASE):
        sources.append("municipios.parquet")
    return " + ".join(sources)


def _execute_query(sql: str) -> DataQueryResult:
    query = _validate_sql(sql)
    record_tool_event("query_allanamientos", "tool_started", {"sql": query})
    connection = duckdb.connect(str(DUCKDB_PATH), read_only=True)
    try:
        dataframe = connection.execute(query).fetchdf()
        row_count = len(dataframe)
        truncated = row_count > MAX_ROWS
        dataframe = dataframe.head(MAX_ROWS)
        source = _query_source(query)
        result = DataQueryResult(
            table_markdown=dataframe.to_markdown(index=False),
            columns=[str(column) for column in dataframe.columns],
            row_count=row_count,
            truncated=truncated,
            sql=query,
            source=source,
        )
        record_tool_event(
            "query_allanamientos",
            "tool_completed",
            {
                "row_count": row_count,
                "truncated": truncated,
                "sql": query,
                "source": source,
            },
        )
        return result
    except Exception as exc:
        record_tool_event("query_allanamientos", "tool_failed", content=str(exc))
        raise
    finally:
        connection.close()


async def query_allanamientos(sql: str) -> DataQueryResult:
    """Ejecuta una consulta SELECT sobre la vista ficticia de allanamientos."""
    return await asyncio.to_thread(_execute_query, sql)
