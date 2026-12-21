"""Key ratios and past quarterly results for one company (data from Yahoo Finance)."""

import pandas as pd

QUARTER_OF_FY = {6: 1, 9: 2, 12: 3, 3: 4}  # Indian financial year starts in April


def quarter_label(quarter_end: pd.Timestamp, indian: bool) -> str:
    """Sep 2026 -> 'Q2 FY27' for Indian companies, 'Sep 2026' for US ones."""
    if indian and quarter_end.month in QUARTER_OF_FY:
        fy = quarter_end.year + 1 if quarter_end.month > 3 else quarter_end.year
        return f"Q{QUARTER_OF_FY[quarter_end.month]} FY{fy % 100:02d}"
    return f"{quarter_end:%b %Y}"


def _first_row(stmt: pd.DataFrame, names: list[str]) -> pd.Series | None:
    for name in names:
        if name in stmt.index:
            return stmt.loc[name]
    return None


def quarterly_results(stmt: pd.DataFrame, indian: bool) -> pd.DataFrame:
    """Turn yfinance's quarterly income statement into one row per quarter, newest first.

    Columns: quarter, revenue, net_profit, margin (%), eps, profit_yoy (%).
    Money is in ₹ crore for Indian companies and $ million for US ones.
    """
    if stmt is None or stmt.empty:
        return pd.DataFrame()
    stmt = stmt[sorted(stmt.columns, reverse=True)]
    revenue = _first_row(stmt, ["Total Revenue", "Operating Revenue"])
    profit = _first_row(stmt, ["Net Income", "Net Income Common Stockholders"])
    eps = _first_row(stmt, ["Diluted EPS", "Basic EPS"])
    if revenue is None or profit is None:
        return pd.DataFrame()

    unit = 1e7 if indian else 1e6  # crore or million
    rows = []
    columns = list(stmt.columns)
    for i, quarter_end in enumerate(columns):
        rev, net = revenue[quarter_end], profit[quarter_end]
        if pd.isna(rev) or pd.isna(net):
            continue
        year_ago = columns[i + 4] if i + 4 < len(columns) else None
        old = profit[year_ago] if year_ago is not None else None
        yoy = (net - old) / abs(old) * 100 if old is not None and pd.notna(old) and old != 0 else None
        rows.append({
            "quarter": quarter_label(pd.Timestamp(quarter_end), indian),
            "revenue": rev / unit,
            "net_profit": net / unit,
            "margin": net / rev * 100 if rev else None,
            "eps": eps[quarter_end] if eps is not None and pd.notna(eps[quarter_end]) else None,
            "profit_yoy": yoy,
        })
    return pd.DataFrame(rows)


def _big_money(value: float, sign: str) -> str:
    if sign == "₹":
        if value >= 1e12:
            return f"₹{value / 1e12:.2f} lakh cr"
        return f"₹{value / 1e7:,.0f} cr"
    for size, word in ((1e12, "T"), (1e9, "B"), (1e6, "M")):
        if value >= size:
            return f"${value / size:.2f}{word}"
    return f"${value:,.0f}"


def key_stats(info: dict, sign: str) -> list[tuple[str, str]]:
    """The 8 numbers on the Fundamentals tab, as (label, text). Missing ones show '—'."""
    def num(key, fmt):
        value = info.get(key)
        return fmt(value) if isinstance(value, (int, float)) else "—"

    low, high = info.get("fiftyTwoWeekLow"), info.get("fiftyTwoWeekHigh")
    week_range = f"{sign}{low:,.0f} – {high:,.0f}" if low and high else "—"
    return [
        ("Market cap", num("marketCap", lambda v: _big_money(v, sign))),
        ("P/E ratio", num("trailingPE", lambda v: f"{v:.1f}")),
        ("P/B ratio", num("priceToBook", lambda v: f"{v:.1f}")),
        ("EPS (last 12 months)", num("trailingEps", lambda v: f"{sign}{v:,.2f}")),
        ("Return on equity", num("returnOnEquity", lambda v: f"{v * 100:.1f}%")),
        # Yahoo gives debt/equity as a percentage (41.2 means 0.41)
        ("Debt / equity", num("debtToEquity", lambda v: f"{v / 100:.2f}")),
        ("Dividend yield", num("trailingAnnualDividendYield", lambda v: f"{v * 100:.2f}%")),
        ("52-week range", week_range),
    ]