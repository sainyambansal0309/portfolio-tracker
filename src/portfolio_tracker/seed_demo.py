from datetime import date, timedelta

import yfinance as yf

from portfolio_tracker.db import DEMO_EMAIL, add_trade, create_tables, get_connection
from portfolio_tracker.portfolio import Trade

# (symbol, side, quantity, date): prices come from the real market close
DEMO_TRADES = [
    ("RELIANCE.NS", "BUY", 10, date(2026, 3, 5)),
    ("AAPL", "BUY", 2, date(2026, 4, 1)),
    ("AAPL", "SELL", 1, date(2026, 5, 4)),
    ("RELIANCE.NS", "BUY", 5, date(2026, 6, 10)),
    ("MSFT", "BUY", 2, date(2026, 6, 15)),
    ("HDFCBANK.NS", "BUY", 8, date(2026, 7, 1)),
    ("RELIANCE.NS", "SELL", 3, date(2026, 9, 15)),
    ("TCS.NS", "BUY", 4, date(2026, 10, 1)),
    ("INFY.NS", "BUY", 3, date(2026, 11, 2)),
]


def close_on_or_after(symbol: str, day: date) -> tuple[float, date]:
    """The real closing price on that day, or the next trading day."""
    history = yf.Ticker(symbol).history(start=day, end=day + timedelta(days=7))
    if history.empty:
        raise ValueError(f"No price for {symbol} around {day}")
    return round(float(history["Close"].iloc[0]), 2), history.index[0].date()


def main() -> None:
    create_tables()
    with get_connection() as conn:
        conn.execute("DELETE FROM trades WHERE user_email = %s", (DEMO_EMAIL,))

    for symbol, side, quantity, day in DEMO_TRADES:
        price, trade_day = close_on_or_after(symbol, day)
        trade_id = add_trade(Trade(symbol, side, quantity, price, trade_day), DEMO_EMAIL)
        print(f"#{trade_id}: {side} {quantity} {symbol} @ {price} on {trade_day}")

    print("Demo portfolio ready.")


if __name__ == "__main__":
    main()