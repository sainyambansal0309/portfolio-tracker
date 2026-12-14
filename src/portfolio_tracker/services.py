from portfolio_tracker.db import DEMO_EMAIL, add_trade, delete_trade, list_trades, load_trades
from portfolio_tracker.market_data import get_price
from portfolio_tracker.portfolio import Trade, build_holdings

DEMO_READ_ONLY = "The demo portfolio is read-only. Sign in with Google to track your own."


class TradeNotFoundError(Exception):
    """Raised when a trade id doesn't exist for this user."""


def record_trade(trade: Trade, user_email: str) -> int:
    """Check a new trade is valid for this user, then save it."""
    if user_email == DEMO_EMAIL:
        raise ValueError(DEMO_READ_ONLY)
    try:
        get_price(trade.symbol)
    except Exception as error:
        raise ValueError(
            f"Couldn't find a price for {trade.symbol}. "
            "Indian stocks need .NS (NSE) or .BO (BSE) at the end, e.g. RELIANCE.NS"
        ) from error

    build_holdings(load_trades(user_email) + [trade])  # raises ValueError if it oversells
    return add_trade(trade, user_email)


def remove_trade(trade_id: int, user_email: str) -> None:
    """Delete one of this user's trades, unless that breaks a later sale."""
    if user_email == DEMO_EMAIL:
        raise ValueError(DEMO_READ_ONLY)
    rows = list_trades(user_email)
    if not any(row["id"] == trade_id for row in rows):
        raise TradeNotFoundError(f"Trade {trade_id} not found")

    remaining = [
        Trade(r["symbol"], r["side"], r["quantity"], r["price"], r["trade_date"])
        for r in rows
        if r["id"] != trade_id
    ]
    try:
        build_holdings(remaining)
    except ValueError as error:
        raise ValueError(
            f"Can't delete this trade: it would break a later sale ({error})"
        ) from error

    delete_trade(trade_id, user_email)