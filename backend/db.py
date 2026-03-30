import os
import sqlite3
import aiosqlite
import logging
from typing import AsyncGenerator
from backend.config import settings

logger = logging.getLogger(__name__)

os.makedirs(os.path.dirname(os.path.abspath(settings.database_url)), exist_ok=True)

CREATE_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS bus_stops (
    node_id     TEXT PRIMARY KEY,
    node_name   TEXT NOT NULL,
    node_no     TEXT,
    gps_lati    REAL,
    gps_long    REAL,
    cached_at   DATETIME DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS arrival_logs (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    station_id   TEXT    NOT NULL,
    route_id     TEXT,
    route_no     TEXT,
    arrival_time INTEGER,
    raw_response TEXT,
    queried_at   DATETIME DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS favorite_stops (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    station_id   TEXT    NOT NULL UNIQUE,
    station_name TEXT,
    memo         TEXT,
    created_at   DATETIME DEFAULT (datetime('now', 'localtime'))
);
"""

def init_db_sync() -> None:
    logger.info(f"[DB] 초기화 → {settings.database_url}")
    with sqlite3.connect(settings.database_url) as conn:
        conn.executescript(CREATE_TABLES_SQL)
        conn.commit()
    logger.info("[DB] 완료")

async def get_db_dep() -> AsyncGenerator[aiosqlite.Connection, None]:
    async with aiosqlite.connect(settings.database_url) as db:
        db.row_factory = aiosqlite.Row
        try:
            yield db
            await db.commit()
        except Exception:
            await db.rollback()
            raise
