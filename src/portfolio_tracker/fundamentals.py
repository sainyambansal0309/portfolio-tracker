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


def quarterly_results(
    stmt: pd.DataFrame, indian: bool, rate: float = 1.0, shares: float | None = None
) -> pd.DataFrame:
    """Turn yfinance's quarterly income statement into one row per quarter, newest first.

    Columns: quarter, revenue, net_profit, margin (%), eps, profit_yoy (%).
    Money is in ₹ crore for Indian companies and $ million for US ones.
    `rate` converts the company's reporting currency (Infosys reports in US dollars).
    `shares` lets us work out EPS for quarters where Yahoo leaves it empty.
    """
    if stmt is None or stmt.empty:
        return pd.DataFrame()
    stmt = stmt[sorted(stmt.columns, reverse=True)]
    revenue = _first_row(stmt, ["Total Revenue", "Operating Revenue"])
    profit = _first_row(stmt, ["Net Income", "Net Income Common Stockholders"])
    eps = _first_row(stmt, ["Diluted EPS", "Basic EPS"])
    if revenue is None or profit is None:
        return pd.DataFrame()

    unit = (1e7 if indian else 1e6) / rate  # crore or million, after converting the currency
    rows = []
    columns = list(stmt.columns)
    for quarter_end in columns:
        rev, net = revenue[quarter_end], profit[quarter_end]
        if pd.isna(rev) or pd.isna(net):
            continue
        # Find last year's quarter by its date: Yahoo sometimes leaves a quarter out.
        last_year = pd.Timestamp(quarter_end) - pd.DateOffset(years=1)
        year_ago = next((c for c in columns if abs((pd.Timestamp(c) - last_year).days) <= 15), None)
        old = profit[year_ago] if year_ago is not None else None
        yoy = (net - old) / abs(old) * 100 if old is not None and pd.notna(old) and old != 0 else None
        quarter_eps = eps[quarter_end] if eps is not None else None
        if pd.notna(quarter_eps):
            quarter_eps = quarter_eps * rate
        else:
            quarter_eps = net * rate / shares if shares else None
        rows.append({
            "quarter": quarter_label(pd.Timestamp(quarter_end), indian),
            "revenue": rev / unit,
            "net_profit": net / unit,
            "margin": net / rev * 100 if rev else None,
            "eps": quarter_eps,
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

def _latest(stmt: pd.DataFrame | None, names: list[str]) -> float | None:
    """The most recent reported value of the first row that exists."""
    if stmt is None or stmt.empty:
        return None
    row = _first_row(stmt[sorted(stmt.columns, reverse=True)], names)
    values = row.dropna() if row is not None else []
    return float(values.iloc[0]) if len(values) else None


def _last_four_quarters(stmt: pd.DataFrame | None, names: list[str]) -> float | None:
    """Sum of the latest four quarters, or None if any of them is missing."""
    if stmt is None or stmt.empty:
        return None
    row = _first_row(stmt[sorted(stmt.columns, reverse=True)], names)
    if row is None or len(row) < 4 or row.iloc[:4].isna().any():
        return None
    return float(row.iloc[:4].sum())


def ratios_from_statements(
    price: float | None,
    shares: float | None,
    income: pd.DataFrame | None,
    balance: pd.DataFrame | None,
    dividends_last_year: float | None = None,
) -> dict:
    """Work out the key ratios ourselves, using the same names as Yahoo's `info`."""
    profit = _last_four_quarters(income, ["Net Income", "Net Income Common Stockholders"])
    revenue = _last_four_quarters(income, ["Total Revenue", "Operating Revenue"])
    equity = _latest(balance, ["Stockholders Equity", "Common Stock Equity"])
    debt = _latest(balance, ["Total Debt"])
    shares = shares or _latest(balance, ["Ordinary Shares Number", "Share Issued"])
    out = {}

    # These compare one statement number with another.
    if equity and equity > 0:
        if profit is not None:
            out["returnOnEquity"] = profit / equity
        if debt is not None:
            out["debtToEquity"] = debt / equity * 100  # Yahoo's format: 41.2 means 0.41

    if price and dividends_last_year is not None:
        out["trailingAnnualDividendYield"] = dividends_last_year / price
    if not price or not shares:
        return out
    market_cap = price * shares
    out["marketCap"] = market_cap

    # These compare the share price with the statements. A few Indian companies report
    # in US dollars; their value then looks like hundreds of times their sales.
    # Show nothing rather than a wrong number.
    if revenue and market_cap / revenue > 60:
        return out
    if profit is not None:
        out["trailingEps"] = profit / shares
        if profit > 0:
            out["trailingPE"] = market_cap / profit
    if equity and equity > 0:
        out["priceToBook"] = market_cap / equity
    return out


def dividends_last_year(ticker) -> float | None:
    """Dividends paid per share in the last 365 days, in the share's own currency."""
    try:
        paid = ticker.dividends
        if not len(paid):
            return 0.0
        year_ago = pd.Timestamp.now(tz=paid.index.tz) - pd.Timedelta(days=365)
        return float(paid[paid.index >= year_ago].sum())
    except Exception:
        return None


def reports_in_dollars(market_cap: float | None, stmt: pd.DataFrame | None) -> bool:
    """A guess for Indian companies when Yahoo doesn't tell us the reporting currency.

    A rupee market value of more than 60 times yearly sales isn't realistic for a normal
    company, so the statements must be in dollars.
    """
    revenue = _last_four_quarters(stmt, ["Total Revenue", "Operating Revenue"])
    return bool(market_cap and revenue and revenue > 0 and market_cap / revenue > 60)


def backup_stats(ticker) -> dict:
    """Key ratios for a yfinance Ticker without using `ticker.info`.

    Each piece is optional: if one request fails, the others are still used.
    """
    def attempt(get):
        try:
            return get()
        except Exception:
            return None

    price = attempt(lambda: float(ticker.fast_info["lastPrice"]))
    out = ratios_from_statements(
        price,
        attempt(lambda: float(ticker.fast_info["shares"])),
        attempt(lambda: ticker.quarterly_income_stmt),
        attempt(lambda: ticker.quarterly_balance_sheet),
        dividends_last_year(ticker),
    )
    low = attempt(lambda: float(ticker.fast_info["yearLow"]))
    high = attempt(lambda: float(ticker.fast_info["yearHigh"]))
    if low and high:
        out["fiftyTwoWeekLow"], out["fiftyTwoWeekHigh"] = low, high
    return out