"""Journal SQLite : état du bot, positions, trades, courbe de capital et événements.

Le simulateur (PaperBroker) y garde aussi son cash : l'état survit aux redémarrages.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from tradingbot.risk import Position

SCHEMA = """
CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS positions (
    symbol TEXT PRIMARY KEY, quantity REAL, entry_price REAL, stop_price REAL,
    take_profit_price REAL, opened_at TEXT, entry_fee REAL, stop_order_id TEXT
);
CREATE TABLE IF NOT EXISTS trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT, mode TEXT, symbol TEXT, entry_time TEXT,
    exit_time TEXT, entry_price REAL, exit_price REAL, quantity REAL, pnl REAL,
    r_multiple REAL, reason TEXT
);
CREATE TABLE IF NOT EXISTS equity (ts TEXT, mode TEXT, equity REAL, cash REAL);
CREATE TABLE IF NOT EXISTS events (ts TEXT, level TEXT, type TEXT, symbol TEXT, message TEXT);
"""


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Journal:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        if str(path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    # --- état clé/valeur ---
    def get(self, key: str, default=None):
        row = self.conn.execute("SELECT value FROM state WHERE key = ?", (key,)).fetchone()
        return json.loads(row["value"]) if row else default

    def set(self, key: str, value) -> None:
        self.conn.execute(
            "INSERT INTO state(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, json.dumps(value)),
        )
        self.conn.commit()

    # --- positions ---
    def save_position(self, pos: Position, stop_order_id: str | None = None) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO positions VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                pos.symbol,
                pos.quantity,
                pos.entry_price,
                pos.stop_price,
                pos.take_profit_price,
                pos.opened_at,
                pos.entry_fee,
                stop_order_id,
            ),
        )
        self.conn.commit()

    def get_position(self, symbol: str) -> Position | None:
        row = self.conn.execute("SELECT * FROM positions WHERE symbol = ?", (symbol,)).fetchone()
        if not row:
            return None
        return Position(
            symbol=row["symbol"],
            quantity=row["quantity"],
            entry_price=row["entry_price"],
            stop_price=row["stop_price"],
            take_profit_price=row["take_profit_price"],
            opened_at=row["opened_at"],
            entry_fee=row["entry_fee"],
        )

    def get_stop_order_id(self, symbol: str) -> str | None:
        row = self.conn.execute(
            "SELECT stop_order_id FROM positions WHERE symbol = ?", (symbol,)
        ).fetchone()
        return row["stop_order_id"] if row else None

    def list_positions(self) -> list[Position]:
        rows = self.conn.execute("SELECT symbol FROM positions").fetchall()
        return [self.get_position(r["symbol"]) for r in rows]

    def delete_position(self, symbol: str) -> None:
        self.conn.execute("DELETE FROM positions WHERE symbol = ?", (symbol,))
        self.conn.commit()

    # --- trades, capital, événements ---
    def record_trade(self, mode: str, trade: dict) -> None:
        self.conn.execute(
            "INSERT INTO trades(mode, symbol, entry_time, exit_time, entry_price, exit_price, "
            "quantity, pnl, r_multiple, reason) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                mode,
                trade["symbol"],
                trade["entry_time"],
                trade["exit_time"],
                trade["entry_price"],
                trade["exit_price"],
                trade["quantity"],
                trade["pnl"],
                trade["r_multiple"],
                trade["reason"],
            ),
        )
        self.conn.commit()

    def list_trades(self, limit: int = 50) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM trades ORDER BY id DESC LIMIT ?", (limit,))
        return [dict(r) for r in rows.fetchall()]

    def record_equity(self, mode: str, equity: float, cash: float) -> None:
        self.conn.execute("INSERT INTO equity VALUES (?, ?, ?, ?)", (now_iso(), mode, equity, cash))
        self.conn.commit()

    def log_event(self, level: str, type_: str, message: str, symbol: str | None = None) -> dict:
        event = {
            "ts": now_iso(),
            "level": level,
            "type": type_,
            "symbol": symbol,
            "message": message,
        }
        self.conn.execute(
            "INSERT INTO events VALUES (?, ?, ?, ?, ?)",
            (event["ts"], level, type_, symbol, message),
        )
        self.conn.commit()
        return event
