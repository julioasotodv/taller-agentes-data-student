# Fase 2 — Subagent-as-a-tool

Esta carpeta parte de una copia funcional de la fase 1. Mantiene la interfaz,
los usuarios, las conversaciones y la persistencia en SQLite, pero añade un
especialista de chistes y una herramienta de delegación.

El objetivo de esta fase es introducir un primer subagente y entender cómo se
delega una tarea concreta sin perder el contexto de la conversación principal.

## Objetivo didáctico

En la fase 1 teníamos un único agente:

```text
Usuario
  → aplicación
  → agente principal
  → Gemini
  → respuesta
```

En esta fase añadiremos un especialista:

```text
Usuario
  → aplicación
  → agente orquestador
       → agente especialista
       → respuesta del especialista
  → respuesta final al usuario
```

La pregunta importante no es solamente “¿cómo llamamos a otro agente?”, sino:

> ¿Qué contexto necesita cada agente y quién es responsable de pasárselo?

## Caso de uso

El chatbot sigue siendo conversacional, pero el agente principal puede delegar
las peticiones de chistes en un agente especialista.

Ejemplos:

- “Cuéntame un chiste sobre Python.”
- “¿Tienes algún chiste sobre bases de datos?”
- “Hazme reír con un chiste de programadores.”

Para una pregunta normal, el orquestador responde directamente:

- “¿Qué es Pydantic AI?”
- “¿Cómo se guarda el historial?”

El agente especialista no debería recibir automáticamente toda la conversación
del usuario. El orquestador debe decidir qué información necesita compartir.

## Contextos que debemos distinguir

En esta fase hay tres contextos diferentes:

### 1. Historial del usuario

Es la conversación persistida en SQLite:

```text
Usuario: Estoy preparando un taller de agentes
Agente: ...
Usuario: ¿Qué debería explicar después?
```

Este historial pertenece a la conversación principal y se utiliza para que el
orquestador mantenga continuidad con el usuario.

### 2. Contexto del orquestador

Es el historial que recibe el agente principal mediante `message_history`.
Incluye las instrucciones del agente y los mensajes anteriores que deben
formar parte de la conversación.

### 3. Contexto del especialista

Es la información que el orquestador decide pasar al subagente. Puede ser:

- La pregunta concreta del usuario.
- Un resumen de la conversación.
- Algunos datos relevantes del historial.
- El resultado de una interacción anterior.

No hay que asumir que el subagente debe recibir el historial completo. Pasar
menos contexto puede reducir ruido, coste y riesgo de mezclar responsabilidades.

## Salida estructurada del especialista

El orquestador de esta fase devuelve texto libre, porque es quien redacta la
respuesta final para el usuario. El especialista de chistes, en cambio, devuelve
un `JokeOutput` para que la herramienta pueda recibir un resultado tipado:

```python
from pydantic_ai import Agent, NativeOutput

joke_agent = Agent(
    build_model(),
    output_type=NativeOutput(JokeOutput),
)
```

`NativeOutput` hace que Pydantic AI utilice la funcionalidad de salida
estructurada nativa del proveedor, en lugar de representar el resultado como
una llamada a la herramienta especial `final_result`. En Gemini se traduce a
JSON nativo con `application/json` y un JSON Schema; en OpenAI se utiliza
Structured Outputs. Esto es especialmente útil cuando un campo contiene texto
natural más largo: el campo sigue estando validado por el esquema, pero no se
transporta como un argumento de herramienta.

El modo por defecto de Pydantic AI para un `BaseModel` es `ToolOutput`, que
también es válido y está soportado por muchos modelos. En este taller usamos
`NativeOutput` en los especialistas estructurados porque tanto Gemini 3 como
los modelos OpenAI compatibles con Structured Outputs pueden expresar el
contrato directamente.

## Arquitectura implementada

La primera implementación trata al subagente como una herramienta del
orquestador:

```text
orchestrator
  └── ask_joke_specialist(topic)
    └── joke_agent.run(...)
```

El orquestador conserva la relación con el usuario. El especialista recibe solo
el tema del chiste y devuelve un `JokeOutput` estructurado. El orquestador recibe
ese resultado como resultado de la herramienta y redacta la respuesta final.

El código se puede seguir en:

- `app/agents/orchestrator_agent.py`: orquestador y herramienta `ask_joke_specialist`.
- `app/agents/joke_agent.py`: especialista y modelo `JokeOutput`.
- `app/agents/model.py`: construcción compartida del modelo configurado.
- `app/execution/trace.py`: traza determinista de delegaciones para la interfaz.

La herramienta sigue utilizando `@agent.tool_plain`. La traza no se obtiene
pidiendo al modelo que diga si ha delegado: la propia función Python registra
el `topic` cuando se ejecuta realmente.

En la interfaz se muestra, por ejemplo:

```text
⚙ Especialista de chistes consultado · Tema: Python
```

## Cómo se registra la delegación

No queremos confiar en una frase generada por el modelo como:

```text
He consultado al especialista.
```

Eso podría ser simplemente texto inventado por el orquestador. En su lugar,
`app/execution/trace.py` mantiene una lista de eventos de la ejecución actual mediante un
`ContextVar`:

```text
petición HTTP
  → inicia una traza vacía
  → se ejecuta ask_joke_specialist(topic)
  → la herramienta registra el topic real
  → termina el agent.run(...)
  → la API devuelve los eventos al frontend
```

El evento tiene esta forma:

```json
{
  "type": "delegation",
  "specialist": "joke_agent",
  "topic": "Python"
}
```

El evento se devuelve en `ChatResponse.events` y se pinta como una actividad
visual debajo de la respuesta. No se guarda como un mensaje de la conversación:
es telemetría de la ejecución, no memoria conversacional.

## Alcance de la fase 2

Esta fase termina con un único especialista de chistes tratado como una
herramienta del orquestador. No incluye handoff entre agentes, un `active_agent`,
un especialista de datos, DuckDB, Text-to-SQL, RAG ni herramientas de consulta
sobre ficheros. Esas capacidades se introducen en las fases posteriores.

## Dos formas de delegar

En sistemas multiagente suelen aparecer dos patrones.

### 1. El especialista responde al orquestador

Es el patrón implementado en esta fase:

```text
Usuario
  → orquestador
  → ask_joke_specialist(topic)
  → joke_agent.run(...)
  → JokeOutput
  → orquestador
  → respuesta final al usuario
```

En Pydantic AI core no necesitamos una clase especial de “subagente”. Un agente
es un objeto Python y podemos ejecutar otro agente desde una herramienta:

```python
@agent.tool_plain
async def ask_joke_specialist(topic: str) -> JokeOutput:
    result = await joke_agent.run(
        f"Cuenta un chiste breve y limpio sobre este tema: {topic}"
    )
    return result.output
```

Usamos `tool_plain` porque la función no necesita `RunContext`. Solo recibe el
argumento que debe decidir el modelo:

```python
topic: str
```

Si necesitáramos acceder a dependencias o estado explícito de la ejecución,
usaríamos `@agent.tool` con un `RunContext` como primer argumento. Para la
traza de esta fase no hace falta: `ContextVar` nos permite registrar el evento
sin cambiar el contrato sencillo de la herramienta.

El historial de la conversación se mantiene en el agente principal. El
especialista no recibe automáticamente `message_history`; recibe explícitamente
el contexto que la herramienta le pasa. En este caso, solo `topic`.

Este patrón es el más adecuado para continuar después con varios especialistas,
combinar resultados y añadir validaciones antes de responder al usuario.

### 2. El especialista responde directamente al usuario

En Pydantic AI core esto se puede implementar a nivel de aplicación haciendo
que un router decida qué agente ejecutar:

```python
if es_peticion_de_chiste:
    result = await joke_agent.run(user_message)
else:
    result = await orchestrator.run(user_message, message_history=history)
```

En este caso no hay una respuesta final del orquestador: la aplicación devuelve
directamente `joke_agent` al frontend. Es un “handoff” controlado por nuestra
aplicación, no una memoria compartida automática entre agentes.

También se pueden construir capacidades de handoff más sofisticadas con las
capacidades avanzadas de Pydantic AI, pero no las introducimos en esta fase:
para el taller es más claro ver primero la llamada normal de un agente desde
una herramienta.

## Qué patrón elegimos

Elegimos que el especialista responda al orquestador porque:

- conserva un único agente como interfaz con el usuario;
- permite combinar después SQL, manuales y calidad de datos;
- hace visible qué contexto se comparte;
- permite validar el resultado antes de mostrarlo;
- evita que cada especialista tenga que gestionar la conversación completa.

La regla es sencilla:

```text
El orquestador conversa con el usuario.
El especialista resuelve una tarea acotada.
El orquestador decide cómo presentar el resultado.
```

De momento no queremos:

- Planificación autónoma compleja.
- Muchos agentes.
- Agentes que compartan una base de datos de memoria sin control.
- Un sistema de mensajes distribuido.
- Pydantic AI Harness.
- Un grafo de ejecución.

La implementación hace visible la llamada al especialista.

## Flujo de un turno con delegación

```text
1. El usuario envía un mensaje.
2. La aplicación carga el historial desde SQLite.
3. El orquestador recibe el mensaje y el historial.
4. El orquestador decide si necesita al especialista.
5. El orquestador llama al especialista con contexto explícito.
6. El especialista devuelve una respuesta estructurada o textual.
7. El orquestador redacta la respuesta final.
8. La aplicación guarda el turno completo en SQLite.
```

En el código, el punto central está en `app/main.py`:

```python
history = decode_history(conversation["history_json"])
trace_token = start_trace()
try:
    result = await agent.run(
        payload.content,
        message_history=history,
    )
finally:
    events = finish_trace(trace_token)
```

La herramienta registra el evento en el momento real de la delegación:

```python
@agent.tool_plain
async def ask_joke_specialist(topic: str) -> JokeOutput:
    record_delegation("joke_agent", topic)
    result = await joke_agent.run(
        f"Cuenta un chiste breve y limpio sobre este tema: {topic}"
    )
    return result.output
```

La memoria persistente sigue funcionando igual que en la fase 1:

```text
SQLite
  → historial principal
  → orquestador
  → subagente, si hace falta
  → respuesta final
  → historial principal actualizado en SQLite
```

El historial del especialista no tiene por qué guardarse como una conversación
independiente. En esta primera aproximación, su resultado puede formar parte
del ciclo interno del turno y solo la respuesta final se persiste como mensaje
del asistente.

La respuesta HTTP contiene dos tipos de información:

```text
message
  → respuesta final que se persiste y aparece en el historial

events
  → eventos técnicos de esta ejecución que se muestran en la interfaz
```

Así podemos demostrar la delegación sin contaminar el historial del usuario con
mensajes internos del orquestador o del especialista.

## Cómo explorar la implementación

La evolución recomendada es:

1. Comparar esta carpeta con `stage_01_basic`.
2. Leer `app/agents/joke_agent.py` y localizar su `output_type`.
3. Leer `app/agents/orchestrator_agent.py` y localizar `ask_joke_specialist`.
4. Observar que la herramienta ejecuta `joke_agent.run(...)`.
5. Identificar que solo se pasa `topic` al especialista.
6. Probar una pregunta normal y una petición de chiste.
7. Verificar que solo la respuesta final del orquestador se guarda en SQLite.
8. Observar el evento visual y compararlo con los logs del servidor.

## Preguntas para los alumnos

- ¿Quién mantiene la conversación con el usuario?
- ¿Qué mensajes necesita realmente el especialista?
- ¿Debemos pasarle el historial completo?
- ¿Cómo sabe el orquestador que debe delegar?
- ¿Qué ocurre si el especialista falla?
- ¿Qué se guarda en SQLite: la respuesta del especialista o la respuesta final?
- ¿Cómo evitaríamos que el subagente respondiera directamente al usuario?
- ¿Qué información debería devolverse de forma estructurada?

## Ejecutar

La aplicación se puede arrancar desde la raíz con:

```bash
uv run uvicorn stage_02_subagent_as_tool.app.main:app --reload
```

Abrir, por ejemplo:

```text
http://127.0.0.1:8000/u/julio
```

Probar al menos:

```text
¿Qué es SQLite?
Cuéntame un chiste sobre Python.
```

En la segunda petición, el modelo principal debería utilizar la herramienta
`ask_joke_specialist`.

La aplicación debería mostrar la respuesta del chiste y una actividad similar a:

```text
⚙ Especialista de chistes consultado · Tema: Python
```

La prueba real de esta fase consiste en comprobar tres cosas:

1. El chiste se genera.
2. El `topic` mostrado coincide con el argumento delegado.
3. La respuesta final se puede recuperar al recargar la conversación.

Para comparar ambas fases:

```text
stage_01_basic  → un agente conversacional
stage_02_subagent_as_tool → orquestador con un especialista de chistes como herramienta
```
