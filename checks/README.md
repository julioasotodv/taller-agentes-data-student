# Checks del taller

Esta carpeta está reservada para comprobaciones pedagógicas independientes de
los tests internos de la implementación de referencia.

Los checks deben:

- indicar claramente qué comportamiento se está verificando;
- fallar con un mensaje útil;
- no depender de igualdad literal de respuestas LLM;
- comprobar routing, tools, persistencia y contratos;
- poder ejecutarse con `uv run`.

La versión inicial del repositorio proporciona los contratos y los README; el
instructor puede añadir un check por ejercicio o entregarlo junto con cada
sesión.
