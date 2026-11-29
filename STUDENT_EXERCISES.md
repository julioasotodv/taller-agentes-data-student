# Guía de ejercicios

Este archivo resume el orden recomendado. No sustituye al README específico de
cada fase.

## Fase 1

Completa `stage_01_basic/app/repositories.py::save_turn`.

La función debe:

- validar el JSON de mensajes de Pydantic AI;
- insertar el mensaje del usuario y el del asistente;
- actualizar `conversations.history_json`;
- actualizar la fecha de modificación;
- devolver el último mensaje con `content_html`.

## Fase 2

Completa
`stage_02_subagent_as_tool/app/agents/orchestrator_agent.py::ask_joke_specialist`.

La tool debe registrar la delegación, ejecutar el especialista con el tema
recibido y devolver su salida estructurada. El especialista no necesita recibir
automáticamente todo el historial.

## Fase 3

Completa `stage_03_handoff/app/execution/context.py::project_context`.

Separa el historial que consume Pydantic AI de los eventos técnicos. Los eventos
no deben convertirse automáticamente en mensajes del modelo.

Después estudia `main.py` y explica cómo se actualiza `active_agent` cuando se
produce un handoff.

## Fase 4

Completa `stage_04_subagents_with_tools/app/tools/allanamientos.py::_validate_sql`.

La validación debe rechazar mutaciones, múltiples sentencias, comentarios
peligrosos y fuentes no autorizadas. Debe permitir consultas `SELECT` y `WITH`
sobre las vistas de datos previstas.

No implementes el control mediante una lista de palabras en el router. La
decisión de utilizar una herramienta pertenece al agente; la ejecución segura
pertenece a Python y DuckDB.

## Fase 5

Completa la integración conceptual del guardarraíl final en
`stage_05_guardrails_observability_eval/app/main.py`.

La respuesta candidata no debe mostrarse directamente. Debe pasar por
`final_guardrail`, registrar la decisión y utilizar `safe_response` cuando la
decisión sea `allow=False`.

## Prompt recomendado para pedir ayuda

```text
Estoy trabajando en la fase 4 del taller.

Completa únicamente la función:
stage_04_subagents_with_tools/app/tools/allanamientos.py::_validate_sql

Restricciones:
- no cambies otras funciones;
- conserva los tipos existentes;
- no añadas dependencias;
- permite SELECT y WITH;
- rechaza operaciones de escritura y fuentes no autorizadas;
- explica primero la estrategia y después muestra solo el código de la función.
```
