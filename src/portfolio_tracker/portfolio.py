from dataclasses import dataclass
from datetime import date
from portfolio_tracker.market_data import get_price

@dataclass
class Trade:
    symbol: str
    side: str          # "BUY" or "SELL"
    quantity: float
    price: float
    trade_date: date


@dataclass
class Holding:
    symbol: str
    quantity: float = 0.0
    avg_cost: float = 0.0
    realized_pnl: float = 0.0

    @property
    def cost_basis(self) -> float:
        """Total money invested in the shares still held."""
        return self.quantity * self.avg_cost


def build_holdings(trades: list[Trade]) -> dict[str, Holding]:
    """Turn a list of trades into current holdings, one per stock."""
    holdings: dict[str, Holding] = {}

    for trade in sorted(trades, key=lambda t: t.trade_date):
        holding = holdings.setdefault(trade.symbol, Holding(trade.symbol))

        if trade.side == "BUY":
            total_cost = holding.cost_basis + trade.quantity * trade.price
            holding.quantity = round(holding.quantity + trade.quantity, 4)
            holding.avg_cost = total_cost / holding.quantity

        elif trade.side == "SELL":
            if trade.quantity > holding.quantity:
                raise ValueError(
                    f"You can't sell {trade.quantity:g} {trade.symbol}: "
                    f"you hold {holding.quantity:g}."
                )
            holding.realized_pnl += (trade.price - holding.avg_cost) * trade.quantity
            holding.quantity = round(holding.quantity - trade.quantity, 4)
            if holding.quantity == 0:
                holding.avg_cost = 0.0

        else:
            raise ValueError(f"Unknown trade side: {trade.side}")

    return holdings


def todays_pnl(trades: list[Trade], price: float, previous_close: float, session: date) -> float:
    """Today's gain or loss on the shares of one stock still held.

    Shares you already owned are compared with the previous close. Shares bought in
    this session are compared with what you paid, because you didn't own them before.
    """
    held = 0.0
    new_quantity = new_cost = 0.0
    for t in trades:
        held += t.quantity if t.side == "BUY" else -t.quantity
        if t.side == "BUY" and t.trade_date >= session:
            new_quantity += t.quantity
            new_cost += t.quantity * t.price
    held = round(held, 4)
    new_held = min(new_quantity, held)
    gain = (held - new_held) * (price - previous_close)
    if new_held > 0:
        gain += new_held * (price - new_cost / new_quantity)
    return gain


def value_holding(holding: Holding, quote: dict | None = None) -> dict:
    """Add live price, market value and unrealized P&L to a holding.

    Pass `quote` (from get_price) if you already have the price; otherwise it's fetched here.
    """
    if holding.quantity == 0:
        price, as_of, market_value = 0.0, "-", 0.0
    else:
        if quote is None:
            quote = get_price(holding.symbol)
        price, as_of = quote["price"], quote["as_of"]
        market_value = holding.quantity * price

    unrealized = market_value - holding.cost_basis
    unrealized_pct = (unrealized / holding.cost_basis * 100) if holding.cost_basis else 0.0

    return {
        "symbol": holding.symbol,
        "quantity": holding.quantity,
        "avg_cost": round(holding.avg_cost, 2),
        "price": round(price, 2),
        "as_of": as_of,
        "invested": round(holding.cost_basis, 2),
        "market_value": round(market_value, 2),
        "unrealized_pnl": round(unrealized, 2),
        "unrealized_pct": round(unrealized_pct, 2),
        "realized_pnl": round(holding.realized_pnl, 2),
        "total_pnl": round(unrealized + holding.realized_pnl, 2),
    }


if __name__ == "__main__":
    trades = [
        Trade("RELIANCE.NS", "BUY", 10, 1250, date(2026, 3, 5)),
        Trade("RELIANCE.NS", "BUY", 5, 1350, date(2026, 6, 10)),
        Trade("RELIANCE.NS", "SELL", 3, 1400, date(2026, 9, 15)),
        Trade("AAPL", "BUY", 2, 300, date(2026, 4, 1)),
        Trade("AAPL", "SELL", 1, 350, date(2026, 5, 1)),
    ]

    for h in build_holdings(trades).values():
        v = value_holding(h)
        print(f"\n{v['symbol']}  (price {v['price']:.2f} as of {v['as_of']})")
        print(f"  Holding:     {v['quantity']:g} @ avg {v['avg_cost']:.2f}")
        print(f"  Invested:    {v['invested']:.2f}")
        print(f"  Value now:   {v['market_value']:.2f}")
        print(f"  Unrealized:  {v['unrealized_pnl']:+.2f} ({v['unrealized_pct']:+.2f}%)")
        print(f"  Realized:    {v['realized_pnl']:+.2f}")
        print(f"  Total P&L:   {v['total_pnl']:+.2f}")
