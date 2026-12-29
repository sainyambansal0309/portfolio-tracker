import os
import time
from pathlib import Path

import psycopg
from dotenv import load_dotenv

from portfolio_tracker.portfolio import Trade

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")
SCHEMA_FILE = Path(__file__).resolve().parents[2] / "schema.sql"
DEMO_EMAIL = "demo@jarvis.app"


def get_connection() -> psycopg.Connection:
    """Open a connection to the portfolio database."""
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL is missing. Add it to your .env file.")
    for attempt in range(3):  # the free database sleeps, so the first try can fail
        try:
            return psycopg.connect(DATABASE_URL, connect_timeout=10)
        except psycopg.OperationalError:
            if attempt == 2:
                raise
            time.sleep(1)


def create_tables() -> None:
    """Create or upgrade the database tables from schema.sql."""
    with get_connection() as conn:
        conn.execute(SCHEMA_FILE.read_text())


def load_trades(user_email: str) -> list[Trade]:
    """One user's trades, oldest first."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT symbol, side, quantity, price, trade_date FROM trades "
            "WHERE user_email = %s ORDER BY trade_date, id",
            (user_email,),
        ).fetchall()

    return [
        Trade(symbol, side, float(quantity), float(price), trade_date)
        for symbol, side, quantity, price, trade_date in rows
    ]


def add_trade(trade: Trade, user_email: str) -> int:
    """Save one trade for a user and return its new id."""
    with get_connection() as conn:
        row = conn.execute(
            "INSERT INTO trades (user_email, symbol, side, quantity, price, trade_date) "
            "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
            (user_email, trade.symbol, trade.side, trade.quantity, trade.price, trade.trade_date),
        ).fetchone()
    return row[0]


def list_trades(user_email: str) -> list[dict]:
    """One user's trades with their ids, oldest first."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, symbol, side, quantity, price, trade_date FROM trades "
            "WHERE user_email = %s ORDER BY trade_date, id",
            (user_email,),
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


def delete_trade(trade_id: int, user_email: str) -> bool:
    """Delete one of a user's trades. Returns True if it existed."""
    with get_connection() as conn:
        cursor = conn.execute(
            "DELETE FROM trades WHERE id = %s AND user_email = %s",
            (trade_id, user_email),
        )
    return cursor.rowcount > 0


if __name__ == "__main__":
    create_tables()
    print("Tables ready")
    for trade in load_trades(DEMO_EMAIL):
        print(trade)
