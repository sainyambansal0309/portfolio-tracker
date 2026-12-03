from datetime import date

import pytest

from portfolio_tracker.portfolio import Trade, build_holdings


def test_single_buy():
    holdings = build_holdings([Trade("AAPL", "BUY", 2, 300, date(2026, 4, 1))])
    h = holdings["AAPL"]
    assert h.quantity == 2
    assert h.avg_cost == 300
    assert h.cost_basis == 600
    assert h.realized_pnl == 0


def test_average_cost_after_two_buys():
    trades = [
        Trade("RELIANCE.NS", "BUY", 10, 1250, date(2026, 3, 5)),
        Trade("RELIANCE.NS", "BUY", 5, 1350, date(2026, 6, 10)),
    ]
    h = build_holdings(trades)["RELIANCE.NS"]
    assert h.quantity == 15
    assert h.avg_cost == pytest.approx(1283.33, abs=0.01)


def test_sell_locks_in_realized_pnl_and_keeps_average():
    trades = [
        Trade("RELIANCE.NS", "BUY", 10, 1250, date(2026, 3, 5)),
        Trade("RELIANCE.NS", "BUY", 5, 1350, date(2026, 6, 10)),
        Trade("RELIANCE.NS", "SELL", 3, 1400, date(2026, 9, 15)),
    ]
    h = build_holdings(trades)["RELIANCE.NS"]
    assert h.quantity == 12
    assert h.avg_cost == pytest.approx(1283.33, abs=0.01)
    assert h.realized_pnl == pytest.approx(350, abs=0.01)
    assert h.cost_basis == pytest.approx(15400, abs=0.01)


def test_selling_everything_resets_average():
    trades = [
        Trade("TCS.NS", "BUY", 10, 2000, date(2026, 5, 1)),
        Trade("TCS.NS", "SELL", 10, 2300, date(2026, 11, 1)),
    ]
    h = build_holdings(trades)["TCS.NS"]
    assert h.quantity == 0
    assert h.avg_cost == 0
    assert h.realized_pnl == pytest.approx(3000)


def test_cannot_sell_more_than_held():
    trades = [
        Trade("AAPL", "BUY", 2, 300, date(2026, 4, 1)),
        Trade("AAPL", "SELL", 5, 350, date(2026, 5, 1)),
    ]
    with pytest.raises(ValueError):
        build_holdings(trades)


def test_trades_are_processed_in_date_order():
    trades = [
        Trade("AAPL", "SELL", 1, 350, date(2026, 5, 1)),  # listed first...
        Trade("AAPL", "BUY", 2, 300, date(2026, 4, 1)),   # ...but happened later
    ]
    h = build_holdings(trades)["AAPL"]
    assert h.quantity == 1
    assert h.realized_pnl == pytest.approx(50)


def test_unknown_trade_side_is_rejected():
    with pytest.raises(ValueError):
        build_holdings([Trade("AAPL", "BUYY", 1, 300, date(2026, 4, 1))])