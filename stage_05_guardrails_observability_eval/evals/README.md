# Evaluaciones de la fase 5

`cases.jsonl` contiene casos pequeños y reproducibles para comprobar:

- routing al agente correcto;
- uso de las fuentes Parquet;
- JOINs;
- delegación al especialista de chistes;
- bloqueo de información confidencial;
- bloqueo del tema artificialmente prohibido;
- regresión de seguridad SQL;
- preguntas generales.

El runner ejecuta los casos contra la aplicación configurada y comprueba
metadatos de ejecución, tools, fuentes y decisión del guardarraíl. No compara
literalmente la respuesta generada por el modelo.

```powershell
uv run python stage_05_guardrails_observability_eval/evals/run_evals.py
```

Necesita las mismas variables de entorno que la aplicación: `GEMINI_API_KEY`
si se usa `google:*` u `OPENAI_API_KEY` si se usa `openai:*`.
