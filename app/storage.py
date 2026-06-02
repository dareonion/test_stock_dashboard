from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Iterable

SCHEMA = """
CREATE TABLE IF NOT EXISTS daily_bars (
    symbol  TEXT    NOT NULL,
    date    TEXT    NOT NULL,
    open    REAL    NOT NULL,
    high    REAL    NOT NULL,
    low     REAL    NOT NULL,
    close   REAL    NOT NULL,
    volume  INTEGER NOT NULL,
    PRIMARY KEY (symbol, date)
);
CREATE INDEX IF NOT EXISTS idx_bars_symbol_date
    ON daily_bars(symbol, date DESC);
"""


def init_db(path: Path) -> None:
    with sqlite3.connect(path) as conn:
        conn.executescript(SCHEMA)


def upsert_bars(path: Path, rows: Iterable[tuple]) -> int:
    rows = list(rows)
    if not rows:
        return 0
    with sqlite3.connect(path) as conn:
        conn.executemany(
            "INSERT OR REPLACE INTO daily_bars(symbol, date, open, high, low, close, volume) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
    return len(rows)


def recent_closes(path: Path, symbol: str, n: int = 30) -> list[float]:
    if not path.exists():
        return []
    with sqlite3.connect(path) as conn:
        cur = conn.execute(
            "SELECT close FROM daily_bars WHERE symbol = ? "
            "ORDER BY date DESC LIMIT ?",
            (symbol, n),
        )
        rows = cur.fetchall()
    # Oldest first so sparkline reads left-to-right
    return [r[0] for r in reversed(rows)]


def row_count(path: Path) -> int:
    if not path.exists():
        return 0
    with sqlite3.connect(path) as conn:
        return conn.execute("SELECT COUNT(*) FROM daily_bars").fetchone()[0]
