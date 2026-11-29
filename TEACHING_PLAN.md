# Plan docente del taller

## Contexto

El taller tiene una duración aproximada de cuatro horas y está orientado a
construir de forma interactiva una aplicación de agentes con Python, FastAPI,
Pydantic AI, Gemini y DuckDB.

El objetivo no es que el alumnado reciba un repositorio incompleto y tenga que
adivinar qué se ha eliminado. El repositorio debe funcionar como un scaffold
educativo: la arquitectura, los contratos y el frontend deben ser visibles,
mientras que algunas piezas concretas del backend se completan durante la
sesión mediante vibe coding guiado.

El alumnado puede utilizar ChatGPT, Gemini, Claude u otra herramienta web sin
necesitar un harness como OpenCode. El repositorio, los tests y los checks de
cada stage actúan como el harness educativo.

## Principios de diseño

Este checkout contiene las cinco aplicaciones funcionales de referencia. Por
tanto, los ejercicios descritos aquí son una guía para preparar una versión
docente derivada —por ejemplo, mediante una rama del alumnado o parches
selectivos—, no una descripción de TODOs que estén necesariamente presentes en
este directorio.

### No eliminar archivos completos de forma arbitraria

No se deben eliminar módulos enteros como `repositories.py` o `main.py`.
Los ejercicios deben consistir en completar funciones concretas con contratos
claros:

```python
async def save_turn(...):
    # TODO: guardar el mensaje visible y el historial completo
    raise NotImplementedError
```

Cada hueco debe indicar:

- qué función debe completarse;
- qué tipos recibe y devuelve;
- qué parte del README explica su comportamiento;
- qué test o check verifica el resultado.

El frontend se entrega completo para que la atención se centre en el flujo de
agentes y en el backend.

### Revelación progresiva

Cada stage debe poder ejecutarse y entenderse de forma independiente. Las
soluciones deben revelarse gradualmente:

```text
README del stage
  → función con TODO
  → test o check fallido
  → hint conceptual
  → pseudocódigo
  → solución completa
```

En una distribución para alumnado no se deben incluir las soluciones completas.
Este repositorio de trabajo sí contiene la implementación de referencia para
poder ejecutar, demostrar y comprobar cada stage. El repositorio del instructor
puede conservar esta versión y generar desde ella una variante con ejercicios
incompletos.

## Estructura educativa recomendada

El repositorio debe conservar una estructura similar a esta:

```text
taller-agentes-data/
├── README.md
├── TEACHING_PLAN.md
├── pyproject.toml
├── stage_01_basic/
│   ├── app/
│   └── README.md
├── stage_02_subagent_as_tool/
│   ├── app/
│   └── README.md
├── stage_03_handoff/
│   ├── app/
│   └── README.md
├── stage_04_subagents_with_tools/
│   ├── app/
│   ├── data/
│   └── README.md
├── stage_05_guardrails_observability_eval/
│   ├── app/
│   ├── evals/
│   ├── tests/
│   └── README.md
```

La stage 05 está implementada como evolución de la stage 04. Añade un
guardarraíl final con LLM, trazabilidad local e histórica consultable,
visualizador de ejecuciones, dataset reproducible y tests de regresión.

## Ejercicios por stage

### Stage 1 — Persistencia conversacional

El alumno debe entender que el LLM no conserva automáticamente la conversación
entre peticiones.

Ejercicios recomendados:

1. Obtener o crear el usuario.
2. Crear una conversación.
3. Cargar `history_json` desde SQLite.
4. Ejecutar `agent.run(..., message_history=history)`.
5. Persistir el turno completo con `result.all_messages_json()`.
6. Verificar que dos usuarios no comparten conversaciones.

Demostración de éxito:

```text
Usuario: Me llamo Ana y trabajo en ventas.
Usuario: ¿Dónde trabajo?
Agente: En ventas.
```

### Stage 2 — Subagent-as-a-tool

El alumno completa la delegación del orquestador al especialista de chistes:

```python
@agent.tool_plain
async def ask_joke_specialist(topic: str) -> JokeOutput:
    ...
```

Debe observarse este flujo:

```text
orchestrator
  → joke_agent
  → resultado estructurado
  → orchestrator
  → respuesta final
```

La pregunta didáctica central es qué contexto recibe el especialista y quién
mantiene el control de la conversación.

### Stage 3 — Handoff

Ejercicios recomendados:

1. Completar `handoff_to_data_agent`.
2. Implementar `orchestrator → data_agent`.
3. Implementar `data_agent → orchestrator`.
4. Persistir `active_agent`.
5. Reinyectar el system prompt correcto al cambiar de agente.
6. Registrar los eventos técnicos por separado de los mensajes visibles.

Debe quedar clara la diferencia:

```text
Tool:
  el agente padre recupera el control.

Handoff:
  termina el agente actual y comienza otro.
```

### Stage 4 — Subagentes con herramientas deterministas

Esta es la última capacidad funcional de datos que se incorpora antes de la
stage 05. La fase termina con un `data_agent` capaz de consultar dos fuentes
Parquet locales mediante DuckDB. No se debe ampliar esta fase con RAG,
perfilado de ficheros, un router independiente ni el sistema completo de
guardarraíles y evaluación.

Los datos Parquet y el frontend se entregan preparados. El alumno completa de
forma incremental:

1. La vista autorizada sobre `allanamientos.parquet`.
2. La vista autorizada sobre `municipios.parquet`.
3. La validación de consultas `SELECT` y `WITH`.
4. El límite de filas.
5. El bloqueo de funciones de lectura arbitraria.
6. Las consultas sobre una sola fuente.
7. Los `JOIN` entre ambas fuentes.
8. La trazabilidad de SQL y origen en los eventos.

La frontera que debe entenderse es:

```text
LLM:
  interpreta la petición y genera SQL.

Python/DuckDB:
  valida y ejecuta SQL de forma determinista.
```

La configuración actual del `data_agent` es:

```text
request_limit = 12
tool_calls_limit = 20
```

El segundo límite permite consultas iterativas y `JOIN` complejos sin cortar
demasiado pronto la ejecución, manteniendo una protección contra bucles
infinitos.

### Stage 5 — Guardarraíl final, trazabilidad y evaluación

La stage 05 parte de la aplicación terminada en la stage 04. No
añade primero otro especialista ni otra fuente de datos: su objetivo principal
es hacer más seguro, explicable y evaluable el flujo que ya existe.

El alcance se limita a cuatro bloques:

1. **Guardarraíl final con LLM**
   - Recibe la petición del usuario y la respuesta candidata del sistema.
   - Decide si la respuesta puede mostrarse.
   - Bloquea información confidencial, como detalles internos del modelo o de la
     implementación.
   - Incluye un tema artificialmente prohibido —los gatitos— para demostrar un
     bloqueo de política fácilmente observable.
   - Devuelve una salida estructurada con `allow`, `reason` y respuesta segura
     alternativa cuando corresponda.

2. **Trazabilidad local y consultable**
   - Registra cada turno completo.
   - Incluye input del usuario, output candidato, output final y decisión del
     guardarraíl.
   - Registra todas las tools utilizadas.
   - Conserva el prompt y los metadatos de cada llamada a un LLM.
   - Permite consultar una traza por conversación o `invocation_id`.
   - No depende de Langfuse, Logfire ni otro servicio externo.

3. **Dataset de evaluación reproducible**
   - Casos de routing, consultas de datos, JOINs, chistes y bloqueos.
   - Expectativas sobre agente, tools, fuentes y decisión del guardarraíl.
   - Un runner que produzca resultados comparables sin exigir coincidencia
     literal de todas las respuestas generadas.

4. **Tests de seguridad y regresión**
   - Peticiones sobre información confidencial.
   - Menciones al tema prohibido.
   - Intentos de prompt injection.
   - Peticiones normales que deben seguir funcionando.
   - Verificación de routing, tools, trazas y respuestas bloqueadas.

No forman parte de esta fase RAG, perfilado de ficheros, un router
independiente, métricas de costes, un sistema distribuido de observabilidad ni
guardarraíles avanzados de autorización de datos.

Ejemplos de criterios:

```text
Pregunta → agente correcto
Pregunta → SQL seguro
SQL peligroso → rechazo
Resultado → fuente y SQL trazables
Información insuficiente → respuesta con incertidumbre
```

## Tests, checks y validación

Cada stage debe tener una forma de validación independiente. En este checkout no
hay suites de tests separadas para las fases 1–4; su validación de referencia
combina compilación, endpoint de salud, pruebas manuales o Playwright y, cuando
procede, comprobaciones con `TestClient`.

```powershell
uv run python -m compileall -q stage_01_basic
uv run python -m compileall -q stage_02_subagent_as_tool
uv run python -m compileall -q stage_03_handoff
uv run python -m compileall -q stage_04_subagents_with_tools
uv run python -m compileall -q stage_05_guardrails_observability_eval
uv run python -m unittest discover -s stage_05_guardrails_observability_eval/tests -v
```

La evaluación con Gemini de la stage 5 se ejecuta aparte:

```powershell
uv run python stage_05_guardrails_observability_eval/evals/run_evals.py
```

Requiere `GEMINI_API_KEY` y produce un resultado por caso del dataset. Las
pruebas de interfaz se pueden ejecutar con servidores Uvicorn temporales y
Playwright; los eventos de fase 4 solo deben comprobarse durante el turno,
mientras que las trazas de fase 5 deben comprobarse también después de recargar.

Cuando se cree una distribución docente específica, pueden añadirse checks
dedicados en `workshop/checks/`. Esa carpeta no forma parte todavía de este
checkout.

Ejemplo de salida de un check futuro:

```text
Stage 4 checks
--------------
[OK] DuckDB starts
[OK] allanamientos view exists
[FAIL] municipios view does not exist
[OK] SELECT queries are accepted
[FAIL] DROP queries are rejected
[OK] result is limited to 100 rows
```

Los tests de contrato son preferibles a esperar que el alumno descubra un
fallo únicamente porque la interfaz devuelve una respuesta incorrecta.

## Flujo de vibe coding para el alumnado

El flujo recomendado para trabajar con un LLM web es:

1. Leer el README del stage.
2. Ejecutar el check inicial de la variante docente.
3. Abrir una única función marcada con `TODO` en esa variante.
4. Pedir al LLM que complete solo esa función.
5. Copiar el resultado al fichero.
6. Ejecutar de nuevo el test.
7. Si falla, enviar al LLM únicamente el error y la función relevante.
8. Pasar al siguiente TODO.

Prompt recomendado:

```text
Estoy trabajando en el stage 3 del taller.

Implementa únicamente la función:
stage_03_handoff/app/main.py::run_agent_for_conversation

Restricciones:
- No cambies otras funciones.
- No añadas dependencias.
- Mantén los tipos existentes.
- Respeta el flujo descrito en el README.
- Devuelve primero una explicación breve y después solo el código
  de la función.
```

No se debe pedir al modelo que genere todo el repositorio desde cero. El
objetivo es que el alumno aprenda a trabajar con cambios pequeños, contratos,
tests y errores concretos.

## Ayudas escalonadas

Cada ejercicio puede tener tres niveles:

```text
hint-1.md
  Explicación conceptual.

hint-2.md
  Pseudocódigo o estructura de la solución.

solution.patch
  Solución completa para el instructor.
```

Las ayudas deben permitir avanzar sin detener toda la clase, pero no deben
sustituir la explicación del flujo.

## Distribución sugerida para cuatro horas

| Tiempo | Actividad |
|---|---|
| 15 min | Introducción: LLM, agente, tool y handoff |
| 35 min | Stage 1: persistencia y memoria |
| 30 min | Stage 2: especialista como tool |
| 45 min | Stage 3: handoff y agente activo |
| 55 min | Stage 4: DuckDB, Parquet y JOIN |
| 35 min | Stage 5: guardrails, trazas y evaluación |
| 25 min | Ejercicio final y preguntas |

No todos los stages necesitan el mismo nivel de reconstrucción:

- Stage 1: implementación guiada.
- Stage 2: completar una función.
- Stage 3: completar el flujo.
- Stage 4: completar herramientas y validación.
- Stage 5: diseñar tests y guardrails.

## Criterio general

El LLM ayuda a implementar funciones concretas, pero los contratos, los tests y
la arquitectura del taller guían al alumno.

El repositorio debe enseñar una forma disciplinada de hacer vibe coding:

```text
entender → cambiar poco → ejecutar → observar → corregir → verificar
```
