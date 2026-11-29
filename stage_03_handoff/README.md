# Fase 3 — Handoff y contexto multiagente

Esta fase parte de `stage_02_subagent_as_tool` y añade un especialista
genérico de datos. El objetivo es comparar dos formas de colaboración entre
agentes:

1. **Delegación como herramienta:** el orquestador llama a un especialista,
   recibe su resultado y continúa la ejecución.
2. **Handoff:** un agente termina su ejecución y la aplicación entrega el
   control a otro agente, que puede responder directamente al usuario.

La fase no implementa todavía DuckDB, Text-to-SQL ni otras herramientas de
datos. Esas capacidades pertenecen a `stage_04_subagents_with_tools`.

## Objetivo didáctico

La pregunta central de esta fase es:

> ¿Qué contexto necesita cada agente y quién decide qué agente ejecuta el
> siguiente turno?

El alumno debe poder distinguir entre:

- el historial conversacional que se guarda en SQLite;
- los mensajes internos que Pydantic AI necesita para continuar un run;
- los eventos técnicos de ejecución;
- la delegación de una tarea concreta;
- el handoff del control de la conversación.

## Arquitectura general

```text
Usuario
  → FastAPI
  → conversación SQLite
  → agente indicado por active_agent
  → Gemini mediante Pydantic AI
  → respuesta final
  → SQLite + eventos de ejecución
```

La conversación tiene dos representaciones separadas:

```text
conversations.history_json
  → historial de ModelMessage para Pydantic AI

messages
  → mensajes visibles para el usuario

execution_events
  → trazabilidad técnica de agentes, handoffs y delegaciones
```

Los eventos técnicos no se convierten automáticamente en mensajes del usuario.
La interfaz los muestra por separado después del mensaje al que pertenecen.

## Agentes de la fase

### `orchestrator`

Es el agente que normalmente recibe el turno. Puede:

- responder preguntas generales;
- delegar peticiones de chistes a `joke_agent`;
- seleccionar `handoff_to_data_agent` cuando la petición pertenece al dominio
  de datos.

### `joke_agent`

Es un especialista sencillo que genera un chiste sobre el tema recibido.
Devuelve un `JokeOutput` estructurado.

### `data_agent`

Es un especialista conceptual sobre datos, bases de datos, SQL, métricas,
calidad y visualización. En esta fase no puede consultar ficheros ni ejecutar
SQL.

Puede:

- responder directamente a preguntas conceptuales de datos;
- devolver el control al orquestador si la petición no pertenece al dominio de
  datos.

Por ejemplo:

```text
¿Qué es una clave primaria?
  → data_agent responde directamente

¿Qué diferencia hay entre OLTP y OLAP?
  → data_agent responde directamente

Cuéntame un chiste sobre gatos
  → data_agent hace handoff al orchestrator
  → orchestrator delega en joke_agent
```

## Los tres recorridos de ejecución

### 1. Delegación como herramienta

`ask_joke_specialist` es una herramienta normal del orquestador. El orquestador
recupera el control después de que el especialista termine.

```text
orchestrator
  → ask_joke_specialist(topic)
      → joke_agent.run(...)
      ← JokeOutput
  → OrchestratorOutput
  → respuesta final al usuario
```

El especialista recibe únicamente el `topic` que el orquestador le pasa. No
recibe automáticamente todo el historial de la conversación.

La herramienta usa `RunContext` para compartir el uso acumulado:

```python
@agent.tool
async def ask_joke_specialist(ctx: RunContext, topic: str) -> JokeOutput:
    result = await joke_agent.run(
        f"Cuenta un chiste breve y limpio sobre este tema: {topic}",
        usage=ctx.usage,
    )
    return result.output
```

El agente hijo sigue siendo una ejecución independiente, pero su consumo se
contabiliza dentro del presupuesto del agente padre.

### 2. Handoff del orquestador al agente de datos

El orquestador no expresa el handoff como una respuesta vacía con un campo de
control. Selecciona una output function:

```text
orchestrator
  → handoff_to_data_agent(request)
  → termina el run del orquestador
  → aplicación
      → establece active_agent=data_agent
      → ejecuta data_agent.run(...)
      → respuesta directa al usuario
```

La output function es distinta de una herramienta normal:

- una tool devuelve su resultado al agente que la llamó;
- una output function finaliza el run actual;
- la aplicación recibe el resultado de la output function;
- la aplicación inicia el agente de destino.

En código, el resultado interno es `DataHandoff`:

```python
class DataHandoff(BaseModel):
    request: str


def handoff_to_data_agent(request: str) -> DataHandoff:
    return DataHandoff(request=request)
```

El modelo decide si debe seleccionar esta salida. La aplicación no contiene un
router de intenciones basado en `if/else`; únicamente ejecuta la transición
indicada por el resultado del agente.

### 3. Handoff del agente de datos al orquestador

Cuando `data_agent` recibe una petición ajena a datos, debe devolver:

```python
DataAgentOutput(
    answer="",
    handoff_to="orchestrator",
)
```

La aplicación entonces:

```text
data_agent
  → DataAgentOutput(handoff_to="orchestrator")
  → establece active_agent=orchestrator
  → ejecuta orchestrator.run(...)
  → orchestrator puede delegar en joke_agent
  → respuesta final al usuario
```

El handoff inverso sigue siendo una decisión estructurada del `data_agent`.
La fase siguiente puede convertirlo también en una output function si se quiere
hacer obligatorio a nivel de ejecución.

## Estado del agente activo

La columna `active_agent` indica quién recibe el siguiente mensaje:

```text
active_agent = orchestrator
  → el siguiente turno empieza en orchestrator

active_agent = data_agent
  → el siguiente turno empieza en data_agent
```

Esto permite que `data_agent` responda durante varios turnos seguidos sin
volver al orquestador para cada pregunta conceptual de datos.

Un handoff cambia este estado. La aplicación persiste el cambio antes de
ejecutar el agente de destino.

## Historial y prompts de sistema

Pydantic AI considera que un `message_history` no vacío ya contiene el prompt
de sistema correspondiente. En una conversación multiagente eso puede ser
incorrecto: el historial puede haber sido producido por otro agente.

Por eso cada ejecución utiliza:

```python
ReinjectSystemPrompt(replace_existing=True)
```

Este capability:

1. elimina del historial inicial los prompts de sistema anteriores;
2. reinserta las instrucciones configuradas para el agente actual;
3. conserva el resto del historial de mensajes.

Sin esta reinyección, `data_agent` podría recibir las instrucciones del
orquestador, o el orquestador podría recibir las instrucciones de `data_agent`.

La traza registra además:

- número de mensajes del historial;
- número de prompts de sistema encontrados;
- si se ha solicitado la reinyección;
- si se ha usado `replace_existing=True`.

## Salidas estructuradas

Los especialistas utilizan `NativeOutput`:

```text
joke_agent
  → JokeOutput

data_agent
  → DataAgentOutput
```

El orquestador tiene dos salidas posibles:

```text
OrchestratorOutput
  → respuesta final

handoff_to_data_agent
  → DataHandoff
  → termina el run y cambia de agente
```

`NativeOutput` solicita al proveedor una respuesta JSON que cumpla el esquema
indicado. La output function del handoff se mantiene separada del modelo de
respuesta para no obligar al orquestador a producir a la vez una respuesta
vacía y una decisión de control.

La implementación puede utilizar `google:gemini-3.1-flash-lite` o un modelo
OpenAI compatible con Structured Outputs, configurado mediante
`PYDANTIC_AI_MODEL`. La compatibilidad entre salida nativa y herramientas puede
variar entre proveedores y familias de modelos; si se cambia de modelo, hay que
comprobar sus capacidades en la versión de Pydantic AI instalada.

## Límites y errores

Cada agente tiene límites explícitos para evitar bucles:

```text
orchestrator:
  10 peticiones, 3 llamadas a tools

data_agent:
  10 peticiones, 3 llamadas a tools

joke_agent:
  8 peticiones, 2 llamadas a tools
```

Si se alcanza un límite o falla una ejecución:

- se registra `agent_failed`;
- se conserva el `invocation_id`;
- la API devuelve una respuesta controlada;
- el turno y sus eventos se guardan de forma separada;
- no se expone un HTTP 500 sin contexto al usuario.

## Eventos de ejecución

Los eventos se registran desde Python, no a partir de una frase generada por el
modelo. Esto evita afirmar que hubo una delegación cuando la tool nunca se
ejecutó.

Los eventos principales son:

```text
user_message
agent_started
delegation
handoff
specialist_result
assistant_message
turn_completed
agent_completed
agent_failed
```

Cada evento contiene, como mínimo:

```json
{
  "invocation_id": "identificador-del-turno",
  "author": "orchestrator",
  "event_type": "handoff",
  "metadata": {
    "from_agent": "orchestrator",
    "to_agent": "data_agent"
  }
}
```

La API devuelve:

```text
message
  → respuesta final visible y persistida

events
  → eventos técnicos del turno
```

La interfaz agrupa los eventos por `invocation_id` y los coloca junto al turno
que los generó.

## Flujo completo de un turno

```text
1. El usuario envía un mensaje.
2. FastAPI carga la conversación propiedad del usuario.
3. SQLite devuelve history_json, active_agent y eventos.
4. project_context valida el historial de ModelMessage.
5. La aplicación inicia una nueva traza.
6. Se ejecuta el agente indicado por active_agent.
7. El agente responde, delega o selecciona un handoff.
8. Si hay handoff, la aplicación cambia active_agent y ejecuta el destino.
9. Se obtiene la respuesta final del turno.
10. Se guardan los mensajes visibles, el historial del modelo y los eventos.
11. La interfaz recarga la conversación y renderiza la respuesta y la traza.
```

El punto central de este flujo está en `app/main.py`. La aplicación coordina
las ejecuciones, pero la decisión de delegar o hacer handoff pertenece al
agente y al modelo.

## Estructura del código

```text
stage_03_handoff/
├── app/
│   ├── main.py
│   ├── database.py
│   ├── repositories.py
│   ├── models.py
│   ├── rendering.py
│   ├── agents/
│   │   ├── orchestrator_agent.py
│   │   ├── joke_agent.py
│   │   ├── data_agent.py
│   │   └── model.py
│   ├── execution/
│   │   ├── context.py
│   │   ├── events.py
│   │   └── trace.py
│   └── static/ y templates/
└── data/
    └── chatbot.db
```

Archivos especialmente relevantes:

- `app/agents/orchestrator_agent.py`: tool de chistes y output function de
  handoff a datos.
- `app/agents/data_agent.py`: especialista conceptual y handoff de vuelta.
- `app/main.py`: selección del agente, ejecución de handoffs y persistencia.
- `app/execution/context.py`: proyección del historial para Pydantic AI.
- `app/execution/events.py`: contrato persistible de eventos.
- `app/execution/trace.py`: captura determinista de eventos durante el turno.
- `app/repositories.py`: aislamiento por usuario y persistencia.

## Qué no forma parte de esta fase

La fase 3 no incluye:

- una herramienta Text-to-SQL;
- RAG;
- un router independiente;
- Pydantic AI Harness;
- grafos de ejecución;
- memoria compartida automática entre especialistas.

La fase 4 reutiliza esta base de delegación y añade herramientas deterministas
para los subagentes.

## Cómo ejecutar

Desde la raíz del proyecto:

```bash
uv run uvicorn stage_03_handoff.app.main:app --reload
```

Abrir:

```text
http://127.0.0.1:8000/u/julio
```

Comprobar la salud de la aplicación:

```text
GET /health
→ {"status": "ok"}
```

Para comprobar los handoffs se recomienda una secuencia como esta:

```text
1. Cuéntame un chiste sobre Python.
2. ¿Qué es una base de datos relacional?
3. ¿Qué diferencia hay entre OLTP y OLAP?
4. Cuéntame un chiste sobre gatos.
5. ¿Qué es una clave primaria?
6. ¿Quién pintó Las Meninas?
```

La secuencia permite observar:

- delegación `orchestrator → joke_agent → orchestrator`;
- handoff `orchestrator → data_agent`;
- varios turnos consecutivos en `data_agent`;
- handoff `data_agent → orchestrator` para una petición ajena a datos;
- persistencia de `active_agent`;
- eventos técnicos visibles en la interfaz.

## Verificación técnica

Después de modificar la fase:

```bash
python -m compileall -q stage_03_handoff
uv run uvicorn stage_03_handoff.app.main:app --reload
```

No se debe añadir `stage_03_handoff/data/chatbot.db` al control de versiones.

## Preguntas para el taller

- ¿Qué diferencia hay entre una tool normal y una output function?
- ¿Por qué el handoff termina el run actual?
- ¿Quién conserva la conversación visible con el usuario?
- ¿Qué contexto recibe `joke_agent`?
- ¿Por qué no se pasa automáticamente todo el historial al especialista?
- ¿Qué problema resuelve `ReinjectSystemPrompt`?
- ¿Qué información se guarda en `history_json`?
- ¿Qué información se guarda en `execution_events`?
- ¿Qué ocurre si se supera un límite de uso?
- ¿Qué cambiaría si el handoff de vuelta también fuese una output function?

## Relación con las fases anteriores y posteriores

```text
stage_01_basic
  → un único agente conversacional

stage_02_subagent_as_tool
  → un especialista como tool del orquestador

stage_03_handoff
  → delegación, handoff, contexto y trazabilidad multiagente

stage_04_subagents_with_tools
  → fase 3 más herramientas deterministas para los especialistas
```
