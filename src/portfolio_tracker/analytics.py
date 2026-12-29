from datetime import date

import pandas as pd

from portfolio_tracker.portfolio import Trade
from portfolio_tracker.prices import full_history


def xirr(cashflows: list[tuple[date, float]]) -> float | None:
    """Yearly return for money that went in and out on different dates.

    Money you put in is negative, money you get back (or hold now) is positive.
    Returns e.g. 0.12 for 12% a year, or None if it can't be worked out.
    """
    amounts = [amount for _, amount in cashflows]
    if not amounts or min(amounts) >= 0 or max(amounts) <= 0:
        return None

    start = min(day for day, _ in cashflows)

    def net_present_value(rate: float) -> float:
        return sum(
            amount / (1 + rate) ** ((day - start).days / 365)
            for day, amount in cashflows
        )

    low, high = -0.9999, 10.0
    if net_present_value(low) * net_present_value(high) > 0:
        return None

    for _ in range(200):
        mid = (low + high) / 2
        if net_present_value(low) * net_present_value(mid) <= 0:
            high = mid
        else:
            low = mid
    return (low + high) / 2


def _daily_closes(symbol: str, start: date) -> pd.Series:
    """Daily closing prices, indexed by plain dates (one row per day).

    Adjusted for splits but not for dividends, because the NIFTY 50 and S&P 500 levels
    don't include dividends either. That keeps the comparison fair.
    """
    history = full_history(symbol, start=start)
    if history.empty:
        raise ValueError(f"No price history for {symbol}")
    closes = history["Close"].dropna()
    series = pd.Series(closes.values, index=pd.to_datetime(closes.index.date))
    return series[~series.index.duplicated(keep="last")]


def portfolio_vs_benchmark(
    trades: list[Trade], benchmark_symbol: str, benchmark_name: str, min_days: int = 5
) -> pd.DataFrame | None:
    """Growth (%) of the portfolio vs an index, from the first trade until today.

    Each day's return = yesterday's holdings at today's prices
                        / yesterday's holdings at yesterday's prices - 1,
    so buying or selling never distorts the comparison.
    """
    if not trades:
        return None

    start = min(t.trade_date for t in trades)
    benchmark = _daily_closes(benchmark_symbol, start)
    if len(benchmark) < 2:
        return None

    calendar = benchmark.index
    symbols = sorted({t.symbol for t in trades})

    prices = pd.DataFrame(index=calendar, columns=symbols, dtype=float)
    for symbol in symbols:
        prices[symbol] = _daily_closes(symbol, start).reindex(calendar).ffill().bfill()

    quantities = pd.DataFrame(0.0, index=calendar, columns=symbols)
    for t in trades:
        trading_days = calendar[calendar >= pd.Timestamp(t.trade_date)]
        if len(trading_days) == 0:
            continue
        signed = t.quantity if t.side == "BUY" else -t.quantity
        quantities.loc[trading_days[0], t.symbol] += signed
    quantities = quantities.cumsum()

    held = quantities.shift(1).fillna(0)
    value_today = (held * prices).sum(axis=1)
    value_yesterday = (held * prices.shift(1)).sum(axis=1)
    daily_return = (value_today / value_yesterday - 1).where(value_yesterday > 0, 0.0)

    holding = (quantities > 0).any(axis=1)
    if not holding.any():
        return None
    first_day = holding.idxmax()
    if len(calendar[calendar >= first_day]) < min_days:
        return None

    portfolio_growth = (1 + daily_return[first_day:]).cumprod() - 1
    benchmark_growth = benchmark[first_day:] / benchmark[first_day] - 1

    return pd.DataFrame({
        "Your portfolio": portfolio_growth * 100,
        benchmark_name: benchmark_growth * 100,
    })
