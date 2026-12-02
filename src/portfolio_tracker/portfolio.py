from dataclasses import dataclass
from datetime import date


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
            holding.quantity += trade.quantity
            holding.avg_cost = total_cost / holding.quantity

        elif trade.side == "SELL":
            if trade.quantity > holding.quantity:
                raise ValueError(
                    f"Cannot sell {trade.quantity} {trade.symbol}: "
                    f"only {holding.quantity} held"
                )
            holding.realized_pnl += (trade.price - holding.avg_cost) * trade.quantity
            holding.quantity -= trade.quantity
            if holding.quantity == 0:
                holding.avg_cost = 0.0

        else:
            raise ValueError(f"Unknown trade side: {trade.side}")

    return holdings


if __name__ == "__main__":
    trades = [
        Trade("RELIANCE.NS", "BUY", 10, 1250, date(2026, 3, 5)),
        Trade("RELIANCE.NS", "BUY", 5, 1350, date(2026, 6, 10)),
        Trade("RELIANCE.NS", "SELL", 3, 1400, date(2026, 9, 15)),
        Trade("AAPL", "BUY", 2, 300, date(2026, 4, 1)),
        Trade("AAPL", "SELL", 1, 350, date(2026, 5, 1)),
    ]

    for h in build_holdings(trades).values():
        print(
            f"{h.symbol}: {h.quantity:g} shares @ avg {h.avg_cost:.2f} | "
            f"invested {h.cost_basis:.2f} | realized P&L {h.realized_pnl:.2f}"
        )