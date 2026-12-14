"""The bot's saved presence (its status line), shared by every server."""

from __future__ import annotations

from dataclasses import dataclass

import aiosqlite


@dataclass(slots=True)
class SavedStatus:
    kind: str
    text: str
    url: str | None = None


async def get(conn: aiosqlite.Connection) -> SavedStatus | None:
    async with conn.execute("SELECT kind, text, url FROM bot_status WHERE id = 1") as cur:
        row = await cur.fetchone()
    return SavedStatus(row["kind"], row["text"], row["url"]) if row else None


async def save(conn: aiosqlite.Connection, status: SavedStatus) -> None:
    await conn.execute(
        """
        INSERT INTO bot_status (id, kind, text, url) VALUES (1, ?, ?, ?)
        ON CONFLICT (id) DO UPDATE SET
            kind = excluded.kind,
            text = excluded.text,
            url = excluded.url,
            updated_at = datetime('now')
        """,
        (status.kind, status.text, status.url),
    )


async def clear(conn: aiosqlite.Connection) -> None:
    await conn.execute("DELETE FROM bot_status WHERE id = 1")
