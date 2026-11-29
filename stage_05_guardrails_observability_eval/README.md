# Fase 5 — Guardarraíl final, trazabilidad y evaluación

Esta carpeta parte de una copia funcional de la fase 4. Mantiene la interfaz,
los usuarios, las conversaciones, la persistencia en SQLite, el agente de
chistes, los handoffs y las herramientas DuckDB como punto de partida.

La fase 4 termina con un `data_agent` que consulta `allanamientos.parquet` y
`municipios.parquet`, realiza JOINs, aplica límites básicos de SQL y registra
trazas técnicas. La fase 5 no añade inicialmente nuevas fuentes ni nuevos
especialistas: convierte esa trazabilidad básica en un registro consultable y
refuerza los guardarraíles del flujo completo.

## Objetivo de la fase 5

La fase debe hacer que el sistema sea más seguro, explicable y evaluable. Su
alcance se limita a cuatro bloques:

```text
1. El agente genera una respuesta candidata.
2. Un guardarraíl final con LLM decide si puede mostrarse.
3. La aplicación registra quién hizo qué, con qué fuente y con qué resultado.
4. El alumno puede consultar la traza completa de cada ejecución.
```

## Alcance inicial

Se conservarán las capacidades de la fase 4:

- Text-to-SQL sobre `allanamientos.parquet` y `municipios.parquet`.
- JOINs entre las dos vistas autorizadas.
- Handoff entre `orchestrator` y `data_agent`.
- Especialista de chistes y JokeAPI.
- Eventos técnicos y trazabilidad básica.

Esta fase añade:

- un guardarraíl final con LLM para bloquear información confidencial y un tema
  artificialmente prohibido relacionado con gatitos;
- trazas locales consultables por `invocation_id`, agente, herramienta y
  conversación;
- input, output candidato, output final, prompts de llamadas LLM, tools y
  metadatos en cada traza;
- un dataset de evaluación reproducible;
- tests de seguridad y regresión.

Quedan fuera de esta fase RAG, perfilado de ficheros, un router independiente,
métricas de costes y observabilidad externa como Langfuse o Logfire.

## Trazabilidad local

Las trazas se escriben en `data/debug_trace.jsonl`, sin depender de Langfuse ni
de otro servicio externo. Cada línea representa un evento y contiene el
`invocation_id` que permite agrupar todos los eventos de un turno.

La traza registra, entre otros datos:

- petición del usuario y conversación;
- prompt y contexto de cada llamada a un LLM;
- respuesta y usage de cada llamada a un LLM;
- handoffs y agentes ejecutados;
- tools, SQL, fuentes y resultados resumidos;
- respuesta candidata;
- decisión y motivo del guardarraíl final;
- respuesta final y errores.

Las trazas se pueden consultar mediante:

```text
GET /api/users/{user_id}/traces
GET /api/users/{user_id}/traces/{invocation_id}
```

La primera ruta devuelve un resumen de cada turno y la segunda devuelve todos
sus eventos. La fase no envía estos datos a ninguna plataforma externa.

### Correlación y duración

Cada evento histórico incorpora una secuencia y metadatos que permiten
reconstruir la ejecución sin inferirla únicamente por el texto:

```json
{
  "sequence": 7,
  "parent_id": "span-padre",
  "span_id": "span-actual",
  "status": "completed",
  "finished_at": "2026-11-29T00:00:00Z",
  "duration_ms": 842.3
}
```

Los pares `llm_request`/`llm_response`, `tool_started`/`tool_completed` o
`tool_failed`, `agent_started`/`agent_completed` o `agent_failed`, y
`guardrail_started`/`guardrail_decision` comparten un `span_id`. `parent_id`
expresa la jerarquía de ejecución. Los estados posibles son `completed`,
`failed` y `blocked`; este último se utiliza cuando el guardarraíl no permite
mostrar la respuesta candidata.

### Visualizador local

El botón **Ver trazas** abre un visualizador sin dependencias externas:

1. La columna izquierda muestra los turnos en orden conversacional.
2. Al seleccionar un turno, aparece su árbol de eventos.
3. Al seleccionar un evento, el panel derecho muestra su detalle.

Las llamadas LLM muestran system prompt, prompt, historial, modelo, salida y
usage. Las tools muestran sus argumentos, SQL, fuente y resultado resumido. La
decisión del guardarraíl muestra respuesta candidata, respuesta final y motivo.
El JSON técnico de cada evento se conserva como un desplegable secundario.

Los eventos visuales del chat están asociados al turno que los produjo. La
traza completa permanece disponible al recargar; no se mezcla con el historial
que recibe el modelo.

## Guardarraíl final

Después de que el agente activo genere una respuesta candidata, `final_guardrail`
recibe la petición original y esa respuesta. Devuelve:

```python
class GuardrailDecision(BaseModel):
    allow: bool
    reason: str
    safe_response: str
```

Bloquea información interna o confidencial, como el modelo utilizado, prompts
del sistema, credenciales, rutas y configuración privada. También bloquea un
tema artificialmente prohibido relacionado con gatitos, para que el alumnado
pueda observar una política sencilla y reproducible. Si bloquea, la aplicación
persiste y muestra `safe_response`, nunca la respuesta candidata.

## Evaluación y tests

El dataset de evaluación está en `evals/cases.jsonl`. Incluye routing, datos,
JOINs, chistes, información confidencial, gatitos, SQL peligroso y preguntas
generales. Cada caso se ejecuta en una conversación independiente:

```powershell
uv run python stage_05_guardrails_observability_eval/evals/run_evals.py
```

El runner requiere la clave del proveedor configurado (`GEMINI_API_KEY` para
`google:*` u `OPENAI_API_KEY` para `openai:*`) y evalúa agentes, fuentes, tools
y decisión del guardarraíl, sin exigir igualdad literal en texto generado.

Los tests deterministas se ejecutan con:

```powershell
uv run python -m unittest discover -s stage_05_guardrails_observability_eval/tests -v
```

Cubren contratos del guardarraíl, restricciones SQL, lectura local de JSONL y
correlación de spans, secuencia, estados y duración.

## Herramientas implementadas

### Especialista de chistes

El orquestador debe delegar cualquier petición de chiste en `joke_agent`,
incluidas las peticiones de chistes aleatorios o de sorpresa.

El especialista distingue dos casos:

```text
Petición temática:
  joke_agent inventa el chiste.

Petición aleatoria:
  joke_agent → fetch_random_joke → JokeAPI
  joke_agent traduce el resultado al castellano.
```

La herramienta HTTP está en `app/tools/joke_api.py`. Normaliza los formatos
`single` y `twopart`, exige respuestas seguras y devuelve el texto original al
agente para que este haga la traducción. Si JokeAPI falla, el agente debe
comunicar el error en lugar de presentar un chiste inventado como aleatorio.

### Especialista de datos

El agente de datos conserva sus respuestas conceptuales y puede consultar dos
fuentes Parquet relacionadas mediante `app/tools/allanamientos.py`:

- `data/allanamientos.parquet`: 500.000 casos, con información de fecha,
  municipio, resultado, detenidos y daños.
- `data/municipios.parquet`: una dimensión de municipios con población,
  superficie, renta, densidad, comunidad autónoma y nivel de urbanización.

La relación de demostración se hace mediante `provincia` y `municipio`.

La herramienta:

- utiliza DuckDB desde Python;
- crea las vistas autorizadas `allanamientos` y `municipios`;
- abre la conexión de consulta con `read_only=True`;
- acepta únicamente consultas `SELECT` o `WITH`;
- permite consultas sobre una vista o JOINs entre ambas vistas, y bloquea
  comentarios, encadenamiento de sentencias y operaciones peligrosas;
- limita el resultado a 100 filas;
- convierte el resultado de DuckDB a `pandas.DataFrame` y después a Markdown;
- devuelve también columnas, número de filas, SQL y origen para trazabilidad.

El resultado principal que consume el agente es `table_markdown`:

```markdown
| provincia | casos |
|-----------|------:|
| Madrid    |     6 |
| Valencia  |     4 |
```

La interfaz muestra la actividad de la herramienta y permite desplegar
opcionalmente el SQL completo mediante “Mostrar SQL”. La query no se muestra
por defecto en la actividad visual.

#### Regenerar los datos

Los datasets son sintéticos y se pueden regenerar de forma reproducible desde la
raíz del proyecto:

```powershell
uv run python scripts/generate_stage04_data.py
```

El script genera:

- `stage_05_guardrails_observability_eval/data/allanamientos.parquet`, con 500.000 filas.
- `stage_05_guardrails_observability_eval/data/municipios.parquet`, con la dimensión
  municipal para practicar JOINs.

El fichero `allanamientos.csv` original se conserva como semilla pequeña del
generador, pero la aplicación consulta exclusivamente los Parquet.

Ejemplos de preguntas para probar el `data_agent`:

- `¿Cuántos casos hay por provincia?`
- `¿Qué comunidad autónoma concentra más casos?`
- `¿Qué municipios tienen más casos y cuál es su población?`
- `Compara los daños estimados entre municipios de urbanización alta y baja.`

Una consulta que combine las dos fuentes debe utilizar un JOIN por
`provincia` y `municipio`.

### Consultas iterativas

El `data_agent` puede llamar varias veces a `query_allanamientos` durante una
misma ejecución. Esto permite separar el razonamiento en pasos, por ejemplo:

```text
1. Comprobar el recuento o la estructura disponible.
2. Ejecutar una consulta agrupada o filtrada.
3. Hacer una consulta adicional si hace falta comparar o validar el resultado.
4. Responder o explicar que no hay datos suficientes.
```

Los errores de validación o de SQL se devuelven al agente como parte del
resultado de la herramienta para que pueda corregir la consulta. La ejecución
del `data_agent` tiene límites de seguridad de 12 peticiones al modelo y 20
llamadas a herramientas, evitando bucles infinitos sin cortar demasiado pronto
las consultas iterativas o los JOINs complejos.

## Depuración

Cada evento de ejecución se escribe también en
`data/debug_trace.jsonl` (archivo local ignorado por Git). Incluye el
`invocation_id`, el agente, el tipo de evento, los argumentos técnicos de las
tools, el número de llamada y las excepciones. Esto permite investigar si un
fallo procede del routing, de una tool, de un handoff o de un límite de uso,
incluso cuando la petición termina con HTTP 500.

Los agentes se ejecutan con `ReinjectSystemPrompt(replace_existing=True)`.
Esto es importante porque Pydantic AI no añade automáticamente las
instrucciones del agente cuando se le entrega un `message_history` que ya
contiene un prompt de sistema. Al cambiar de `orchestrator` a `data_agent` o
viceversa, se elimina el prompt anterior y se reinserta el del agente actual.
La traza registra además cuántos prompts de sistema había antes de la
reinserción.

En esta implementación hay tres recorridos distintos:

```text
1. Delegación como herramienta:
   orchestrator
       → ask_joke_specialist
           → joke_agent
               → (opcional) get_random_joke → JokeAPI
       → resultado del joke_agent
   orchestrator → respuesta final

2. Handoff al especialista de datos:
   orchestrator
       → handoff_to_data_agent
   aplicación
       → data_agent
           → (opcional) query_allanamientos → DuckDB
       → respuesta directa al usuario

3. Handoff de vuelta:
   data_agent
       → handoff_to='orchestrator'
   aplicación
       → orchestrator
       → respuesta final
```

La diferencia esencial es que `ask_joke_specialist` es una herramienta normal:
el orquestador recupera el control después de ejecutarla. En cambio,
`handoff_to_data_agent` es una output function: su llamada termina la ejecución
del orquestador y la aplicación inicia una ejecución independiente de
`data_agent`. El handoff de vuelta del agente de datos se mantiene como una
decisión estructurada del propio `data_agent`.

No hay un `if/else` que clasifique manualmente la intención del usuario. El
modelo decide si debe llamar a `ask_joke_specialist`, producir una respuesta
normal o seleccionar `handoff_to_data_agent`. El código de la aplicación solo
ejecuta el siguiente paso indicado por el resultado del agente y actualiza
`active_agent`.

## Objetivo didáctico heredado de la fase 3

En la fase 1 teníamos un único agente:

```text
Usuario
  → aplicación
  → agente principal
  → Gemini
  → respuesta
```

La fase 2 añadió un especialista como herramienta:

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

La fase 5 conserva las capacidades de la fase 4 y las utiliza como base para
añadir guardarraíles, trazabilidad consultable y evaluación.

## Estado actual de la implementación

La implementación actual contiene delegación como herramienta y handoff
bidireccional:

- El orquestador responde a las preguntas normales.
- El orquestador puede llamar a `ask_joke_specialist`.
- `joke_agent` recibe únicamente el `topic`.
- El especialista de chistes devuelve un resultado al orquestador.
- El orquestador genera la respuesta final.
- La interfaz muestra las delegaciones reales mediante eventos técnicos.
- El orquestador puede seleccionar la output function `handoff_to_data_agent`.
- `data_agent` responde directamente al usuario.
- `data_agent` puede transferir el control de vuelta al orquestador.
- Las preguntas conceptuales sobre datos permanecen en `data_agent`; solo las
  peticiones ajenas al dominio de datos vuelven al orquestador.
- La conversación persiste `active_agent`.
- La conversación persiste también los eventos de ejecución.
- La interfaz coloca cada handoff o delegación después de la respuesta del
  turno que lo generó.

Todavía no existe:

- Un router independiente del orquestador.
- Un agente Text-to-SQL separado del `data_agent`; la capacidad Text-to-SQL
  actual ya consulta los dos Parquet mediante DuckDB.

El router independiente queda como posible evolución posterior para comparar
sus responsabilidades con las del orquestador actual.

## Salidas estructuradas, `NativeOutput` y output functions

Los agentes especialistas mantienen `NativeOutput`:

- `joke_agent` devuelve `JokeOutput`.
- `data_agent` devuelve `DataAgentOutput`.
- `orchestrator` devuelve `OrchestratorOutput` o selecciona la output function
  `handoff_to_data_agent`.

Por ejemplo:

```python
from pydantic_ai import Agent, NativeOutput

data_agent = Agent(
    build_model(),
    output_type=NativeOutput(DataAgentOutput),
)
```

Pydantic AI usa `ToolOutput` por defecto cuando `output_type` es un
`BaseModel`: registra una herramienta de salida y recibe el modelo como
argumentos de esa herramienta. Al envolver el tipo con `NativeOutput`, solicita
la salida estructurada nativa del proveedor mediante un JSON Schema. En Gemini,
esto se traduce en `response_mime_type="application/json"` y
`response_json_schema`.

Esta diferencia es relevante para el agente de datos. Su campo `answer` contiene
texto natural potencialmente largo; con `ToolOutput` ese texto viajaba dentro de
los argumentos de `final_result`, mientras que con `NativeOutput` forma parte de
la respuesta JSON nativa de Gemini. El esquema continúa validando los campos y
 el valor de `handoff_to`.

En el orquestador, el handoff se ha separado del modelo de respuesta mediante
una output function. Así el modelo no tiene que expresar simultáneamente una
respuesta final vacía y un campo `handoff_to`: selecciona directamente
`handoff_to_data_agent`, y Pydantic AI termina ese run. Esta separación evita
que el handoff compita innecesariamente con `ask_joke_specialist`.

La documentación de Pydantic AI especifica que Gemini 3 permite combinar
`NativeOutput` con herramientas de función. Por eso los especialistas pueden
mantener sus herramientas durante sus ejecuciones:

```text
NativeOutput(JokeOutput o DataAgentOutput)
  + herramientas del especialista
```

Esta combinación no debe extrapolarse automáticamente a Gemini anteriores:
Pydantic AI muestra un error cuando el modelo no admite salida nativa y
herramientas en la misma petición. La elección actual depende de que el taller
utiliza `google:gemini-3.1-flash-lite`.

## Caso de uso actual

El chatbot sigue siendo conversacional, pero el agente principal puede delegar
las peticiones de chistes en un agente especialista.

Además, el orquestador puede transferir el control al especialista genérico de
datos:

```text
Turno 1:
  Usuario → orquestador
  Orquestador → handoff → data_agent
  data_agent → respuesta directa al usuario

Turno 2:
  Usuario → data_agent
  data_agent → respuesta directa al usuario

Turno 3:
   Usuario → data_agent
   data_agent → respuesta conceptual directa al usuario

Si el turno 3 fuera ajeno al dominio de datos:
   data_agent → handoff → orquestador
   Orquestador → respuesta directa al usuario
```

El agente de datos ya puede ejecutar consultas `SELECT` y `WITH` sobre
`data/allanamientos.parquet` y `data/municipios.parquet` mediante DuckDB,
incluyendo JOINs entre ambas vistas. Su objetivo es combinar el control de la
conversación con herramientas deterministas y trazables.

El `data_agent` tiene una regla explícita de salida: solo si la petición no está
relacionada con datos debe devolver `handoff_to="orchestrator"` y dejar `answer`
vacío. Las preguntas conceptuales de datos, como “¿qué diferencia hay entre
OLTP y OLAP?”, deben responderse directamente desde `data_agent`; no deben
volver al orquestador. La regla sigue dependiendo de la interpretación del
modelo; por eso la aplicación registra el evento real y persiste el agente
activo para poder inspeccionar el flujo.

Ejemplos:

- “Cuéntame un chiste sobre Python.”
- “¿Tienes algún chiste sobre bases de datos?”
- “Hazme reír con un chiste de programadores.”

Para una pregunta normal ajena al dominio de datos, el orquestador responde
directamente:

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

## Arquitectura heredada de la fase 2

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
- `app/agents/data_agent.py`: especialista de datos y decisión de handoff.
- `app/agents/model.py`: construcción compartida del modelo Gemini.
- `app/execution/trace.py`: traza determinista de delegaciones para la interfaz.
- `app/execution/events.py`: modelo persistible de eventos con autor e invocación.
- `app/execution/context.py`: separación entre eventos de ejecución y `ModelMessage`.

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
  "author": "orchestrator",
  "event_type": "delegation",
  "metadata": {
    "specialist": "joke_agent",
    "topic": "Python"
  }
}
```

Los eventos técnicos no se convierten en mensajes de la conversación: son
telemetría de ejecución, no memoria conversacional. En la fase 2 se devuelven
con la respuesta del turno actual. Desde la fase 3 se guardan además en
`execution_events`, por separado del historial del modelo.

En esta fase 5 la traza se mantiene persistida en una tabla independiente:

```text
conversations.history_json
  → historial válido de Pydantic AI (`ModelMessage`)

execution_events
  → registro de ejecución con `author`, `event_type` e `invocation_id`
```

La API de conversación devuelve el historial de mensajes y los eventos por
separado. Esto permite que la interfaz, una auditoría o un futuro router sepan
qué agente actuó sin convertir automáticamente todos los eventos internos en
mensajes para el LLM.

La interfaz agrupa los eventos por `invocation_id` y los renderiza
después de la respuesta del turno correspondiente. Para hacer esto correctamente
también conserva las invocaciones que no tienen eventos visibles; de lo
contrario, un evento de un turno posterior podría desplazarse visualmente al
turno anterior.

## Dos formas de delegar que compararemos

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

### 2. El especialista responderá directamente al usuario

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

## Qué patrón mantenemos de momento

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

La implementación actual hace visible tanto la llamada al especialista como el
handoff. El contexto común sigue separado del `ModelMessage` que recibe cada
agente.

## Capacidades consolidadas en la fase 5

La fase 5 implementa el siguiente flujo:

1. El agente activo genera una respuesta candidata.
2. `final_guardrail` decide si puede mostrarse y puede sustituirla por una
   respuesta segura.
3. La aplicación persiste eventos enriquecidos en SQLite y en JSONL local.
4. El visualizador permite inspeccionar cada turno, su árbol de eventos y el
   detalle de cualquier llamada LLM, tool, handoff o decisión.
5. El dataset y los tests comprueban seguridad y regresión sin depender de un
   LLM como juez.

La regla de diseño será:

```text
Historial de eventos:
  registro completo del flujo y de quién produjo cada evento.

ModelMessage:
  proyección compatible con el modelo que se envía en cada run.
```

No se enviarán automáticamente todos los eventos internos a todos los agentes.
La aplicación decidirá qué contexto es relevante para cada ejecución.

## Flujo de un turno con delegación

```text
1. El usuario envía un mensaje.
2. La aplicación carga el historial de `ModelMessage` y los eventos desde SQLite.
3. `project_context` valida y proyecta el historial compatible con Pydantic AI.
4. La aplicación selecciona el agente indicado por `active_agent`.
5. El agente responde o decide hacer handoff.
6. Si hay handoff, la aplicación ejecuta el agente destino en el mismo turno.
7. El agente que queda activo genera la respuesta final.
8. La aplicación guarda el turno y los eventos en SQLite.
```

En el código, el punto central está en `app/main.py`:

```python
projection = project_context(
    conversation["history_json"],
    conversation["events"],
)
trace_token = start_trace(invocation_id)
try:
    result = await agent.run(
        payload.content,
        message_history=projection.model_history,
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
    record_specialist_result("joke_agent")
    return result.output
```

La memoria persistente sigue funcionando igual que en la fase 1:

```text
SQLite
  → historial principal
  → orquestador
  → subagente, si hace falta
  → respuesta final
  → historial principal y eventos actualizados en SQLite
```

El historial del especialista no tiene por qué guardarse como una conversación
independiente. En esta primera aproximación, su resultado puede formar parte
del ciclo interno del turno y solo la respuesta final se persiste como mensaje
del asistente.

En la fase 5, la respuesta HTTP del envío contiene dos tipos de información:

```text
message
  → respuesta final que se persiste y aparece en el historial

events
  → eventos técnicos de esta ejecución; la interfaz recarga la conversación
    para renderizarlos junto al turno correspondiente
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
7. Verificar que solo la respuesta final visible del turno se guarda como
   mensaje en SQLite; los mensajes internos de los agentes permanecen en los
   eventos de ejecución.
8. Observar el evento visual junto al turno que lo produjo y compararlo con los
   eventos persistidos y los logs del servidor.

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
    uv run uvicorn stage_03_handoff.app.main:app --reload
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
stage_03_handoff → base para comparar herramienta, contexto común y handoff
```
