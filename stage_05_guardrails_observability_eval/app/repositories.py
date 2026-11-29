import json
from typing import Iterable

from pydantic_ai.messages import ModelMessagesTypeAdapter

from .database import connection
from .execution.events import ExecutionEvent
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
            "DELETE FROM execution_events WHERE conversation_id = ?",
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
            SELECT id, title, history_json, active_agent, updated_at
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
        cursor = await db.execute(
            """
            SELECT id, invocation_id, author, event_type, content, metadata_json,
                   created_at, sequence, parent_id, span_id, status, finished_at,
                   duration_ms
            FROM execution_events
            WHERE conversation_id = ?
            ORDER BY created_at, id
            """,
            (conversation_id,),
        )
        result["events"] = [
            ExecutionEvent(
                id=row["id"],
                invocation_id=row["invocation_id"],
                author=row["author"],
                event_type=row["event_type"],
                content=row["content"],
                metadata=json.loads(row["metadata_json"]),
                created_at=row["created_at"],
                sequence=row["sequence"],
                parent_id=row["parent_id"],
                span_id=row["span_id"],
                status=row["status"],
                finished_at=row["finished_at"],
                duration_ms=row["duration_ms"],
            )
            for row in await cursor.fetchall()
        ]
        return result


async def set_active_agent(conversation_id: int, user_id: int, agent_name: str) -> bool:
    async with connection() as db:
        cursor = await db.execute(
            """
            UPDATE conversations
            SET active_agent = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ? AND user_id = ?
            """,
            (agent_name, conversation_id, user_id),
        )
        await db.commit()
        return cursor.rowcount == 1


async def save_turn(
    conversation_id: int,
    user_content: str,
    assistant_content: str,
    all_messages_json: str | bytes,
    events: Iterable[ExecutionEvent] = (),
) -> dict:
    if isinstance(all_messages_json, bytes):
        all_messages_json = all_messages_json.decode("utf-8")

    # Validate before writing: the database must only contain valid Pydantic AI history.
    ModelMessagesTypeAdapter.validate_json(all_messages_json)

    async with connection() as db:
        await db.execute(
            """
            INSERT INTO messages (conversation_id, role, content)
            VALUES (?, 'user', ?), (?, 'assistant', ?)
            """,
            (conversation_id, user_content, conversation_id, assistant_content),
        )
        await db.execute(
            """
            UPDATE conversations
            SET history_json = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (all_messages_json, conversation_id),
        )
        for event in events:
            await db.execute(
                """
                INSERT INTO execution_events (
                    id, conversation_id, invocation_id, author, event_type,
                    content, metadata_json, created_at, sequence, parent_id,
                    span_id, status, finished_at, duration_ms
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event.id,
                    conversation_id,
                    event.invocation_id,
                    event.author,
                    event.event_type,
                    event.content,
                    json.dumps(event.metadata, ensure_ascii=False),
                    event.created_at.isoformat(),
                    event.sequence,
                    event.parent_id,
                    event.span_id,
                    event.status,
                    event.finished_at.isoformat() if event.finished_at else None,
                    event.duration_ms,
                ),
            )
        await db.commit()

        cursor = await db.execute(
            """
            SELECT id, role, content, created_at
            FROM messages
            WHERE conversation_id = ?
            ORDER BY id DESC
            LIMIT 1
            """,
            (conversation_id,),
        )
        message = dict(await cursor.fetchone())
        message["content_html"] = render_markdown(message["content"])
        return message


def decode_history(history_json: str):
    return ModelMessagesTypeAdapter.validate_json(history_json or json.dumps([]))
