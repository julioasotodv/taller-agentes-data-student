# Fase 1 — Chatbot básico con memoria

Esta aplicación es el resultado final de la primera fase del taller. El objetivo
es reconstruirla leyendo el código y siguiendo el recorrido de una petición.

## Usuarios

Cada usuario tiene una URL propia:

```text
http://localhost:8000/u/julio
http://localhost:8000/u/pepe
```

El identificador de la URL se utiliza para recuperar únicamente las
conversaciones de ese usuario. Esta es una identificación didáctica, no un
sistema de autenticación real.

## Recorrido de una petición

```text
Usuario
  -> navegador
  -> POST /api/users/{user_id}/conversations/{conversation_id}/messages
  -> FastAPI verifica que la conversación pertenece al usuario
  -> SQLite devuelve history_json
  -> Pydantic AI reconstruye message_history
  -> agent.run(mensaje_nuevo, message_history=history)
  -> el proveedor configurado recibe el contexto y genera la respuesta
  -> SQLite guarda el nuevo turno y el history_json actualizado
  -> FastAPI devuelve la respuesta
  -> navegador muestra el mensaje
```

## Cómo funciona la memoria

La memoria conversacional no es una propiedad mágica del LLM. Un LLM no
recuerda una petición HTTP anterior por el hecho de haberla recibido. La
aplicación tiene que enviarle de nuevo los mensajes relevantes en cada turno.

Supongamos que el usuario mantiene esta conversación:

```text
Turno 1
Usuario: Me llamo Ana y trabajo con ventas.
Agente: Encantado, Ana.

Turno 2
Usuario: ¿Qué te he dicho sobre mi trabajo?
```

Cuando llega el segundo mensaje, la aplicación hace aproximadamente esto:

```python
conversation = await get_conversation(conversation_id, database_user_id)
history = decode_history(conversation["history_json"])

result = await agent.run(
    "¿Qué te he dicho sobre mi trabajo?",
    message_history=history,
)
```

El agente recibe el mensaje nuevo junto con el historial del primer turno. Por
eso puede responder que Ana trabaja con ventas.

Después de obtener la respuesta, se guarda el resultado completo:

```python
await save_turn(
    conversation_id=conversation_id,
    user_content=user_message,
    assistant_content=result.output,
    all_messages_json=result.all_messages_json(),
)
```

En el siguiente turno se vuelve a repetir el ciclo:

```text
SQLite
  -> historial anterior
  -> mensaje actual
  -> modelo
  -> respuesta
  -> historial actualizado en SQLite
```

Esto significa que SQLite es la memoria persistente de esta aplicación, pero no
es el contexto que el proveedor entiende directamente. Antes de llamar al modelo,
Pydantic AI deserializa `history_json` y lo convierte en mensajes de su modelo
interno. Después, esos mensajes se vuelven a serializar para almacenarlos.

## Dos representaciones en SQLite

La aplicación guarda la conversación de dos formas:

```text
conversations.history_json
  -> historial completo y serializado de Pydantic AI
  -> se utiliza para construir message_history en el siguiente turno

messages
  -> mensajes sencillos con role, content y fecha
  -> se utiliza para pintar la conversación en el frontend
```

No son dos memorias independientes. La tabla `messages` es una representación
legible para la interfaz, mientras que `history_json` conserva la estructura que
Pydantic AI necesita para reproducir el contexto del modelo.

## Qué ocurre si borramos la conversación

Al borrar una conversación se eliminan:

1. Sus filas de `messages`.
2. La fila de `conversations`, incluido su `history_json`.

En el siguiente mensaje ya no queda ningún contexto anterior que enviar a
Gemini. La conversación empieza de nuevo.

## Puntos de entrada

- `app/main.py`: aplicación FastAPI y endpoints.
- `app/agents/orchestrator_agent.py`: definición del agente Pydantic AI.
- `app/agents/model.py`: construcción del modelo configurado.
- `app/database.py`: creación de la base de datos.
- `app/repositories.py`: persistencia de usuarios, conversaciones y mensajes.
- `app/models.py`: modelos de entrada y salida de la API.
- `app/templates/chat.html`: estructura de la interfaz.
- `app/static/app.js`: interacción con la API.
- `app/static/styles.css`: presentación visual.

## Decisiones deliberadamente sencillas

- Los usuarios se crean al visitar su URL; todavía no hay autenticación.
- Se pueden probar varios usuarios cambiando el identificador de la URL.
- El historial interno de Pydantic AI se guarda como JSON en la conversación.
- La tabla `messages` guarda además una representación legible para pintar la UI.
- No se usa streaming todavía.
- No hay subagentes ni herramientas.

En el cuadro de mensaje, `Enter` envía el mensaje y `Shift+Enter` inserta un
salto de línea.

Cada conversación tiene también un botón para borrarla. El borrado elimina la
conversación y sus mensajes, y solo puede operar sobre conversaciones del
usuario indicado en la URL.

La siguiente mejora natural sería separar la identidad del usuario demo y añadir
una sesión web real, pero no forma parte de esta primera fase.
