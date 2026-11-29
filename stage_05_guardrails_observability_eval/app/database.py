from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import aiosqlite

from .config import DATA_DIR, DATABASE_PATH


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_key TEXT NOT NULL UNIQUE DEFAULT 'julio',
    name TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    title TEXT NOT NULL,
    history_json TEXT NOT NULL DEFAULT '[]',
    active_agent TEXT NOT NULL DEFAULT 'orchestrator',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL REFERENCES conversations(id),
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS execution_events (
    id TEXT PRIMARY KEY,
    conversation_id INTEGER NOT NULL REFERENCES conversations(id),
    invocation_id TEXT NOT NULL,
    author TEXT NOT NULL,
    event_type TEXT NOT NULL,
    content TEXT,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    sequence INTEGER NOT NULL DEFAULT 0,
    parent_id TEXT,
    span_id TEXT,
    status TEXT,
    finished_at TEXT,
    duration_ms REAL
);

CREATE INDEX IF NOT EXISTS idx_execution_events_conversation
    ON execution_events(conversation_id, created_at, id);
"""


@asynccontextmanager
async def connection() -> AsyncIterator[aiosqlite.Connection]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    db = await aiosqlite.connect(DATABASE_PATH)
    db.row_factory = aiosqlite.Row
    try:
        yield db
    finally:
        await db.close()


async def initialise_database() -> None:
    async with connection() as db:
        await db.executescript(SCHEMA)
        cursor = await db.execute("PRAGMA table_info(users)")
        columns = {row["name"] for row in await cursor.fetchall()}
        if "user_key" not in columns:
            await db.execute(
                "ALTER TABLE users ADD COLUMN user_key TEXT NOT NULL DEFAULT 'julio'"
            )
            await db.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_user_key ON users(user_key)"
            )
        cursor = await db.execute("PRAGMA table_info(conversations)")
        conversation_columns = {row["name"] for row in await cursor.fetchall()}
        if "active_agent" not in conversation_columns:
            await db.execute(
                "ALTER TABLE conversations ADD COLUMN active_agent TEXT NOT NULL DEFAULT 'orchestrator'"
            )
        cursor = await db.execute("PRAGMA table_info(execution_events)")
        event_columns = {row["name"] for row in await cursor.fetchall()}
        event_migrations = {
            "sequence": "ALTER TABLE execution_events ADD COLUMN sequence INTEGER NOT NULL DEFAULT 0",
            "parent_id": "ALTER TABLE execution_events ADD COLUMN parent_id TEXT",
            "span_id": "ALTER TABLE execution_events ADD COLUMN span_id TEXT",
            "status": "ALTER TABLE execution_events ADD COLUMN status TEXT",
            "finished_at": "ALTER TABLE execution_events ADD COLUMN finished_at TEXT",
            "duration_ms": "ALTER TABLE execution_events ADD COLUMN duration_ms REAL",
        }
        for column, migration in event_migrations.items():
            if column not in event_columns:
                await db.execute(migration)
        await db.commit()
