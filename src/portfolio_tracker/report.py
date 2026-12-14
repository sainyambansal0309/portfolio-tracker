from portfolio_tracker.db import DEMO_EMAIL, load_trades
from portfolio_tracker.portfolio import build_holdings, value_holding


def print_report() -> None:
    """Load trades from the database and print live P&L for each holding."""
    trades = load_trades(DEMO_EMAIL)
    print(f"Loaded {len(trades)} trades from the database")

    for holding in build_holdings(trades).values():
        v = value_holding(holding)
        print(f"\n{v['symbol']}  (price {v['price']:.2f} as of {v['as_of']})")
        print(f"  Holding:     {v['quantity']:g} @ avg {v['avg_cost']:.2f}")
        print(f"  Invested:    {v['invested']:.2f}")
        print(f"  Value now:   {v['market_value']:.2f}")
        print(f"  Unrealized:  {v['unrealized_pnl']:+.2f} ({v['unrealized_pct']:+.2f}%)")
        print(f"  Realized:    {v['realized_pnl']:+.2f}")
        print(f"  Total P&L:   {v['total_pnl']:+.2f}")


if __name__ == "__main__":
    print_report()