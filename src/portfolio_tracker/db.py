import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv

from portfolio_tracker.portfolio import Trade

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")
SCHEMA_FILE = Path(__file__).resolve().parents[2] / "schema.sql"

def get_connection() -> psycopg.Connection:

    """Open a connection to the portfolio database."""
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL is missing. Add it to your .env file.")
    return psycopg.connect(DATABASE_URL)

def create_tables() -> None:
    """Create the database tables from schema.sql (safe to run repeatedly)."""
    with get_connection() as conn:
        conn.execute(SCHEMA_FILE.read_text())


def load_trades() -> list[Trade]:
    """Read all trades from the database, oldest first."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT symbol, side, quantity, price, trade_date "
            "FROM trades ORDER BY trade_date, id"
        ).fetchall()

    return [
        Trade(symbol, side, float(quantity), float(price), trade_date)
        for symbol, side, quantity, price, trade_date in rows
    ]


def add_trade(trade: Trade) -> int:
    """Save one trade to the database and return its new id."""
    with get_connection() as conn:
        row = conn.execute(
            "INSERT INTO trades (symbol, side, quantity, price, trade_date) "
            "VALUES (%s, %s, %s, %s, %s) RETURNING id",
            (trade.symbol, trade.side, trade.quantity, trade.price, trade.trade_date),
        ).fetchone()
    return row[0]

def list_trades() -> list[dict]:
    """Return all trades with their ids, oldest first."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, symbol, side, quantity, price, trade_date "
            "FROM trades ORDER BY trade_date, id"
        ).fetchall()

    return [
        {
            "id": trade_id,
            "symbol": symbol,
            "side": side,
            "quantity": float(quantity),
            "price": float(price),
            "trade_date": trade_date,
        }
        for trade_id, symbol, side, quantity, price, trade_date in rows
    ]


def delete_trade(trade_id: int) -> bool:
    """Delete one trade. Return True if it existed."""
    with get_connection() as conn:
        cursor = conn.execute("DELETE FROM trades WHERE id = %s", (trade_id,))
    return cursor.rowcount > 0

if __name__ == "__main__":
    create_tables()
    print("Tables Ready")
    for trade in load_trades():
        print(trade)