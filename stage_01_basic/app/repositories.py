import json

from pydantic_ai.messages import ModelMessagesTypeAdapter

from .database import connection
from .rendering import render_markdown

DEFAULT_USER_KEY = "julio"


async def get_or_create_user(user_key: str = DEFAULT_USER_KEY) -> int:
    async with connection() as db:
        cursor = await db.execute(
            "SELECT id FROM users WHERE user_key = ? ORDER BY id LIMIT 1",
            (user_key,),
        )
        row = await cursor.fetchone()
        if row:
            return row["id"]

        cursor = await db.execute(
            "INSERT INTO users (user_key, name) VALUES (?, ?)",
            (user_key, user_key),
        )
        await db.commit()
        return cursor.lastrowid


async def list_conversations(user_id: int) -> list[dict]:
    async with connection() as db:
        cursor = await db.execute(
            """
            SELECT id, title, updated_at
            FROM conversations
            WHERE user_id = ?
            ORDER BY updated_at DESC, id DESC
            """,
            (user_id,),
        )
        return [dict(row) for row in await cursor.fetchall()]


async def create_conversation(user_id: int, title: str) -> int:
    async with connection() as db:
        cursor = await db.execute(
            """
            INSERT INTO conversations (user_id, title)
            VALUES (?, ?)
            """,
            (user_id, title),
        )
        await db.commit()
        return cursor.lastrowid


async def delete_conversation(conversation_id: int, user_id: int) -> bool:
    async with connection() as db:
        cursor = await db.execute(
            """
            SELECT id
            FROM conversations
            WHERE id = ? AND user_id = ?
            """,
            (conversation_id, user_id),
        )
        if await cursor.fetchone() is None:
            return False

        await db.execute(
            "DELETE FROM messages WHERE conversation_id = ?",
            (conversation_id,),
        )
        await db.execute(
            "DELETE FROM conversations WHERE id = ? AND user_id = ?",
            (conversation_id, user_id),
        )
        await db.commit()
        return True


async def get_conversation(conversation_id: int, user_id: int) -> dict | None:
    async with connection() as db:
        cursor = await db.execute(
            """
            SELECT id, title, history_json, updated_at
            FROM conversations
            WHERE id = ? AND user_id = ?
            """,
            (conversation_id, user_id),
        )
        conversation = await cursor.fetchone()
        if conversation is None:
            return None

        cursor = await db.execute(
            """
            SELECT id, role, content, created_at
            FROM messages
            WHERE conversation_id = ?
            ORDER BY id
            """,
            (conversation_id,),
        )
        result = dict(conversation)
        result["messages"] = [
            {
                **dict(row),
                "content_html": render_markdown(row["content"]),
            }
            for row in await cursor.fetchall()
        ]
        return result


async def save_turn(
    conversation_id: int,
    user_content: str,
    assistant_content: str,
    all_messages_json: str | bytes,
) -> dict:
    # TODO del taller:
    # valida el historial, guarda los dos mensajes y actualiza history_json.
    # Consulta el README de la fase 1 y conserva la comprobación de ownership
    # realizada por la ruta HTTP.
    raise NotImplementedError("Ejercicio pendiente: implementar save_turn")


def decode_history(history_json: str):
    return ModelMessagesTypeAdapter.validate_json(history_json or json.dumps([]))
