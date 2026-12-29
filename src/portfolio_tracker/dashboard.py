from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from html import escape
import re

import pandas as pd
import streamlit as st
import yfinance as yf
import base64
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from portfolio_tracker.db import DEMO_EMAIL, create_tables, load_trades
from portfolio_tracker.market_data import exchange_today, get_price, is_indian, search_stocks
from portfolio_tracker.portfolio import Trade, build_holdings, todays_pnl, value_holding
from portfolio_tracker.prices import chart_details, full_history, get_latest_price
from portfolio_tracker.services import record_trade
from pathlib import Path
from portfolio_tracker.analytics import portfolio_vs_benchmark, xirr
import portfolio_tracker.analytics as analytics
from portfolio_tracker.styles import inject_styles, jarvis_icon
from portfolio_tracker.formatting import group_indian, money, pct
from portfolio_tracker.fundamentals import (
    backup_stats, book_value, dividends_last_year, key_stats, price_to_book, quarterly_results,
    reported_currency, statement_currency, total_shares,
)
from portfolio_tracker.health import health_checks, score_label, total_score
from portfolio_tracker.news import company_news

st.set_page_config(page_title="Jarvis", page_icon=jarvis_icon(), layout="wide")
inject_styles()

@st.cache_resource(show_spinner=False)
def init_database() -> bool:
    """Create or upgrade the database tables once, when the app starts."""
    create_tables()
    return True


@st.cache_data(ttl=300, show_spinner=False)
def user_trades(user_email: str) -> list[Trade]:
    """The user's trades from the database. Cleared after every new trade."""
    return load_trades(user_email)


@st.cache_data(ttl=300, show_spinner=False)
def price_of(symbol: str) -> dict:
    """Live price for one stock, kept for 5 minutes so pages load fast."""
    return get_price(symbol)


# Remember downloaded price histories for an hour, so the benchmark
# comparison doesn't download them again after every trade.
# (Streamlit re-runs this file on every click, so only wrap it the first time.)
if not hasattr(analytics._daily_closes, "clear"):
    analytics._daily_closes = st.cache_data(ttl=3600, show_spinner=False)(analytics._daily_closes)


def refresh_after_trade() -> None:
    """After a trade only the trade list and things built from it are out of date."""
    user_trades.clear()
    compare_with_index.clear()

NAVY = "#0B1F3A"
CARD_NAVY = "#0E1524"
BORDER = "#1C2638"
MUTED = "#8A96AD"
UP_GREEN = "#4ADE80"
DOWN_RED = "#F87171"
BRAND_BLUE = "#1E3A8A"
SIGNAL_BLUE = "#3B82F6"
SOFT_TEXT = "#C9D2E0"


LOGO_FILE = Path(__file__).resolve().parents[2] / "assets" / "jarvis-logo-white.png"


def logo_svg(height: int = 40) -> str:
    """Fallback drawing of the E1 logo: a rising J with a signal-blue dot, then ARVIS."""
    width = round(height * 265 / 64)
    return (
        f'<svg width="{width}" height="{height}" viewBox="0 0 265 64" xmlns="http://www.w3.org/2000/svg">'
        '<path d="M8 36 Q8 56 23 56 Q37 56 40 42 L49 12" fill="none" stroke="#FFFFFF" '
        'stroke-width="9" stroke-linecap="round"/>'
        f'<circle cx="51" cy="7" r="6.5" fill="{SIGNAL_BLUE}"/>'
        '<text x="62" y="56" font-family="Inter, Segoe UI, Arial, sans-serif" font-weight="700" '
        'font-size="52" letter-spacing="2" fill="#FFFFFF">ARVIS</text>'
        "</svg>"
    )


def logo_html(height: int = 40) -> str:
    """The logo as an <img>: the real PNG if it exists, otherwise the drawn version."""
    if LOGO_FILE.exists():
        encoded = base64.b64encode(LOGO_FILE.read_bytes()).decode()
        mime = "image/png"
    else:
        encoded = base64.b64encode(logo_svg(height).encode()).decode()
        mime = "image/svg+xml"
    return f'<img src="data:{mime};base64,{encoded}" alt="Jarvis" style="height:{height}px;">'


def show_banner() -> None:
    """Just the logo, for the landing and privacy pages."""
    st.html(f'<div style="padding:4px 0 12px;">{logo_html(28)}</div>')


def start_demo() -> None:
    st.session_state["demo"] = True


def exit_demo() -> None:
    st.session_state["demo"] = False


def preview_chart_img() -> str:
    """A small sample line chart (as an <img>, because st.html removes <svg> tags)."""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 500 150" preserveAspectRatio="none">'
        '<polyline fill="none" stroke="#8A96AD" stroke-width="1.5" stroke-dasharray="5 5" '
        'points="0,110 50,104 100,98 150,100 200,88 250,92 300,80 350,84 400,72 450,76 500,68"/>'
        '<polyline fill="none" stroke="#3B82F6" stroke-width="2.4" '
        'points="0,110 50,96 100,88 150,100 200,78 250,70 300,86 350,62 400,58 450,44 500,40"/></svg>'
    )
    encoded = base64.b64encode(svg.encode()).decode()
    return f'<img src="data:image/svg+xml;base64,{encoded}" alt="" style="width:100%;height:150px;display:block;">'


def landing_preview() -> str:
    """The product preview card on the right of the landing page (sample numbers)."""
    rows = [("RELIANCE", "NSE", "−3.9%", DOWN_RED), ("TCS", "NSE", "+10.0%", UP_GREEN), ("AAPL", "NASDAQ", "+15.9%", UP_GREEN)]
    lines = "".join(
        f'<div style="display:flex;justify-content:space-between;padding:11px 0;border-top:1px solid {BORDER};'
        f'font-size:13px;"><span style="font-weight:600;">{name} <span style="color:#6B7891;font-weight:400;">'
        f'{exchange}</span></span><span style="color:{colour};font-variant-numeric:tabular-nums;">{change}</span></div>'
        for name, exchange, change, colour in rows
    )
    return (
        f'<div style="background:{CARD_NAVY};border:1px solid {BORDER};border-radius:18px;padding:22px;'
        f'box-shadow:0 30px 80px rgba(0,0,0,0.45);">'
        f'<div style="display:flex;justify-content:space-between;align-items:baseline;">'
        f'<div><div style="font-size:12px;color:{MUTED};">Portfolio value · sample</div>'
        f'<div style="font-size:30px;font-weight:600;margin-top:4px;font-variant-numeric:tabular-nums;">₹62,900</div></div>'
        f'<div style="font-size:13px;color:{UP_GREEN};font-weight:600;">+₹540 today</div></div>'
        f'<div style="margin-top:16px;">{preview_chart_img()}</div>'
        f'<div style="display:flex;gap:16px;font-size:11px;color:{MUTED};margin:8px 0 6px;">'
        f'<span><span style="color:{SIGNAL_BLUE}">━</span> Your portfolio</span>'
        f'<span>╌ NIFTY 50</span></div>{lines}</div>'
    )


def show_landing() -> None:
    """The page visitors see before signing in."""
    logo_col, _, demo_col, login_col = st.columns([2, 3.2, 1.4, 1.4], vertical_alignment="center")
    logo_col.html(logo_html(26))
    demo_col.button("Try the demo", on_click=start_demo, key="top_demo", width="stretch")
    login_col.button("Sign in", on_click=st.login, key="top_login", width="stretch")

    st.html('<div style="height:48px;"></div>')
    text_col, preview_col = st.columns([1.05, 1], gap="large", vertical_alignment="center")
    with text_col:
        st.html(
            '<div style="font-size:13px;color:#93B4F5;font-weight:500;">Indian + US stocks, one place</div>'
            '<h1 style="margin:16px 0 0;font-family:\'Space Grotesk\',sans-serif;font-weight:600;font-size:clamp(36px,4.4vw,54px);'
            'line-height:1.05;letter-spacing:-0.02em;color:#E6EBF2;">'
            'I wanted to see all my stocks in one place. So I built Jarvis.</h1>'
            '<p style="margin:22px 0 0;font-size:17px;line-height:1.6;color:#A3AEC2;max-width:520px;">'
            'I invest in both Indian and US stocks, and no app showed them properly side by side. '
            'Jarvis tracks both with live prices, compares you honestly against the NIFTY 50 and the '
            'S&amp;P 500, and tells you what moved your money today.</p>'
        )
        google_col, demo_col2 = st.columns(2)
        google_col.button("Continue with Google", on_click=st.login, key="landing_login", width="stretch")
        demo_col2.button("Look around the demo", on_click=start_demo, key="landing_demo", width="stretch")
        st.caption("Free. No broker login needed. You type in your own trades.")
    preview_col.html(landing_preview())

    st.html('<div style="height:56px;"></div>')
    features = [
        ("Two markets, kept apart", "Rupees stay rupees and dollars stay dollars, with one combined total in ₹ at today's rate."),
        ("An honest scorecard", "Would an index fund have done better? Jarvis shows you, day by day, even when the answer is yes."),
        ("Every stock, explained", "Charts, six months of news with sources, and the company's quarterly results in one place."),
    ]
    cells = "".join(
        f'<div style="flex:1 1 260px;padding:28px {28 if i else 0}px 28px {28 if i else 0}px;'
        f'{"border-left:1px solid " + BORDER + ";" if i else ""}">'
        f'<div style="font-family:\'Space Grotesk\',sans-serif;font-size:18px;font-weight:600;color:#E6EBF2;">{title}</div>'
        f'<p style="margin:8px 0 0;font-size:14px;line-height:1.6;color:#A3AEC2;">{text}</p></div>'
        for i, (title, text) in enumerate(features)
    )
    st.html(f'<div style="display:flex;flex-wrap:wrap;border-top:1px solid {BORDER};'
            f'border-bottom:1px solid {BORDER};">{cells}</div>')

    st.html(
        f'<div style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:12px;font-size:12px;'
        f'color:#6B7891;margin-top:28px;"><span>Built by Sainyam Bansal, CSE at VIT. Prices from Finnhub and '
        f'Yahoo Finance, may be delayed. For tracking only, not investment advice.</span>'
        f'<span style="display:flex;gap:18px;"><a href="/?page=privacy" target="_self" style="color:{MUTED};">'
        f'Privacy policy</a><a href="https://github.com/sainyambansal0309/portfolio-tracker" target="_blank" '
        f'rel="noopener noreferrer" style="color:{MUTED};">GitHub</a></span></div>'
    )


PRIVACY_CONTACT = "sainyam.bansal0309@gmail.com"

PRIVACY_TEXT = f"""
## Privacy policy
_Last updated: 19 December 2026_

Jarvis is a personal portfolio tracker built by Sainyam Bansal.

### What we collect
- **Your Google account name and email**, when you sign in with Google. We use them only to identify your account.
- **The trades you place in Jarvis**: stock, buy or sell, quantity, price and date.

### How we use it
Only to show you your own portfolio, profit and loss, and charts. Each person can see only their own trades.

### Where it's stored
In a PostgreSQL database hosted by Neon. The app runs on Streamlit Community Cloud.

### What we don't do
We don't sell or share your data or show ads. We don't access your Google contacts, files or anything else in your Google account.

### Market data
Prices come from Yahoo Finance and Finnhub. Only stock symbols are sent to them, never your personal information.

### Deleting your data
To delete a trade or all your data, email {PRIVACY_CONTACT}.

### Not investment advice
Jarvis is for tracking only. Prices may be delayed, and nothing here is investment advice.
"""

if st.query_params.get("page") == "privacy":
    show_banner()
    st.button("← Back", on_click=st.query_params.clear)
    st.markdown(PRIVACY_TEXT)
    st.stop()

is_demo = st.session_state.get("demo", False)

if not st.user.is_logged_in and not is_demo:
    show_landing()
    st.stop()

if is_demo and not st.user.is_logged_in:
    user_email = DEMO_EMAIL
else:
    user_email = st.user.email

try:
    init_database()
    user_trades(user_email)  # remembered, so the pages below don't ask the database again
except Exception:
    st.error("Jarvis can't reach its database right now. Your trades are safe. "
             "Please refresh the page in a minute.")
    st.stop()

PERIODS = {
    "1D": ("1d", "5m"),
    "1M": ("1mo", "1d"),
    "6M": ("6mo", "1d"),
    "1Y": ("1y", "1d"),
    "5Y": ("5y", "1wk"),
}


@st.cache_data(ttl=300, show_spinner=False)
def load_history(symbol: str, period: str, interval: str) -> pd.DataFrame:
    """Price history for the chart, refreshed every 5 minutes."""
    history = full_history(symbol, period=period, interval=interval)
    return history.dropna(subset=["Close"]) if not history.empty else history


def load_company_name(symbol: str) -> str:
    """The company's full name, or the symbol if we can't find it."""
    info = load_info(symbol)
    return info.get("longName") or info.get("shortName") or symbol


def exchange_label(symbol: str) -> str:
    if symbol.endswith(".NS"):
        return "NSE"
    if symbol.endswith(".BO"):
        return "BSE"
    return "US"


def tradingview_url(symbol: str) -> str:
    """Link to the stock's page on TradingView's website."""
    if symbol.endswith(".NS"):
        return f"https://www.tradingview.com/symbols/NSE-{re.sub('[&-]', '_', symbol[:-3])}/"
    if symbol.endswith(".BO"):
        return f"https://www.tradingview.com/symbols/BSE-{re.sub('[&-]', '_', symbol[:-3])}/"
    return f"https://www.tradingview.com/symbols/{symbol.replace('-', '.')}/"


def back_to_portfolio() -> None:
    """Leave the stock page and clear the table selection."""
    st.query_params.clear()
    for key in ("holdings_₹", "holdings_$"):
        st.session_state.pop(key, None)


NAV_ITEMS = [
    ("portfolio", "Portfolio"),
    ("market", "You vs Market"),
    ("brief", "Daily Brief"),
    ("health", "Health Score"),
]
IST = timezone(timedelta(hours=5, minutes=30))
BENCHMARKS = {"India": ("^NSEI", "NIFTY 50"), "US": ("^GSPC", "S&P 500")}


def go_to(page: str) -> None:
    """Switch to another page and clear any selected stock."""
    st.query_params.clear()
    if page != "portfolio":
        st.query_params["page"] = page
    # Forget old clicks on the page bar and the holdings table, so the new page starts clean.
    for key in [k for k in st.session_state if k.startswith("nav_") or k in ("holdings_₹", "holdings_$")]:
        del st.session_state[key]


def nav_clicked(key: str, current: str) -> None:
    """Runs when a page pill is clicked: open that page (clicking the open page keeps it)."""
    go_to(st.session_state.get(key) or current)


def show_header(current: str) -> None:
    """Top bar: logo on the left, page pills in the middle, account menu on the right."""
    logo_col, nav_col, account_col = st.columns([1.2, 3, 1.2], vertical_alignment="center")
    logo_col.html(logo_html(26))

    labels = dict(NAV_ITEMS)
    with nav_col:
        st.segmented_control(
            "Pages",
            options=list(labels),
            required=current in labels,
            format_func=labels.get,
            default=current if current in labels else None,
            label_visibility="collapsed",
            key=f"nav_{current}",
            on_change=nav_clicked,
            args=(f"nav_{current}", current),
        )

    with account_col:
        if is_demo and not st.user.is_logged_in:
            with st.popover("Demo account", width="stretch"):
                st.caption("You're looking at a sample portfolio. Sign in to track your own.")
                st.button("Continue with Google", type="primary", on_click=st.login, key="demo_login")
                st.button("Exit demo", on_click=exit_demo)
        else:
            first_name = (st.user.name or "Account").split()[0]
            with st.popover(first_name, width="stretch"):
                st.caption(st.user.email)
                st.button("Log out", on_click=st.logout)


MARKET_HOURS = {
    "India": ("NSE", "Asia/Kolkata", (9, 15), (15, 30)),
    "US": ("US market", "America/New_York", (9, 30), (16, 0)),
}


@st.cache_data(ttl=300, show_spinner=False)
def last_trading_day(market: str) -> date:
    """The day the market's index last moved, which tells us about holidays."""
    symbol = BENCHMARKS[market][0]
    return yf.Ticker(symbol).history(period="1d", interval="5m").index[-1].date()


def market_status(market: str = "India") -> str:
    """'NSE open' / 'US market closed', using that exchange's own clock and holidays."""
    name, zone, (open_h, open_m), (close_h, close_m) = MARKET_HOURS[market]
    now = datetime.now(ZoneInfo(zone))
    minutes = now.hour * 60 + now.minute
    is_open = now.weekday() < 5 and open_h * 60 + open_m <= minutes < close_h * 60 + close_m
    # Prices arrive up to 15 minutes late, so check for a holiday once the day is under way.
    if is_open and minutes >= open_h * 60 + open_m + 30:
        try:
            is_open = last_trading_day(market) == now.date()
        except Exception:
            pass
    dot = "#22C55E" if is_open else "#64748B"
    word = "open" if is_open else "closed"
    return (
        f'<span style="display:inline-flex;align-items:center;gap:8px;color:{MUTED};font-size:13px;">'
        f'<span style="width:8px;height:8px;border-radius:50%;background:{dot};"></span>{name} {word}</span>'
    )


def show_greeting() -> None:
    """Date and market status, then a time-of-day greeting with the user's first name."""
    now = datetime.now(IST)
    market = st.session_state.get("market_switch") or "India"
    part = "morning" if now.hour < 12 else "afternoon" if now.hour < 17 else "evening"
    name = ""
    if st.user.is_logged_in and st.user.name:
        name = ", " + st.user.name.split()[0]
    st.html(
        f'<div style="display:flex;gap:18px;align-items:center;color:{MUTED};font-size:13px;margin-top:8px;">'
        f'<span>{now:%A}, {now.day} {now:%B}</span>{market_status(market)}</div>'
    )
    st.markdown(f"## Good {part}{name}")


def today_in_india() -> date:
    """The server's clock runs on UTC, which is still yesterday until 5:30 AM in India."""
    return datetime.now(IST).date()


def load_comparison(user_email: str, market: str):
    """Growth vs the index and XIRR, or (None, None) if a price source is down right now."""
    try:
        return compare_with_index(user_email, market)
    except Exception:
        return None, None


@st.cache_data(ttl=1800, show_spinner=False)
def compare_with_index(user_email: str, market: str):
    """Growth vs the index, plus XIRR, for one market's trades."""
    trades = [
        t for t in user_trades(user_email)
        if is_indian(t.symbol) == (market == "India")
    ]
    if not trades:
        return None, None

    benchmark_symbol, benchmark_name = BENCHMARKS[market]
    growth = portfolio_vs_benchmark(trades, benchmark_symbol, benchmark_name)

    current_value = sum(
        value_holding(h, price_of(h.symbol))["market_value"]
        for h in build_holdings(trades).values()
        if h.quantity > 0
    )
    cashflows = [
        (t.trade_date, -t.quantity * t.price if t.side == "BUY" else t.quantity * t.price)
        for t in trades
    ]
    cashflows.append((today_in_india(), current_value))
    first_trade = min(t.trade_date for t in trades)
    annual = xirr(cashflows) if (today_in_india() - first_trade).days >= 90 else None
    return growth, annual


def show_comparison_page(user_email: str) -> None:
    """The You vs Market page."""
    st.markdown("## You vs the market")
    st.caption(
        "Your returns compared with the index over the same days. Returns are time-weighted, "
        "so adding or withdrawing money doesn't distort the comparison."
    )

    india_tab, us_tab = st.tabs(["India vs NIFTY 50", "US vs S&P 500"])
    for tab, market in ((india_tab, "India"), (us_tab, "US")):
        with tab:
            growth, annual = load_comparison(user_email, market)
            if growth is None:
                st.info(
                    "Nothing to compare yet. This appears once your investments have about "
                    "a week of trading days. If they already do, try again in a few minutes."
                )
                continue

            name = BENCHMARKS[market][1]
            yours = growth["Your portfolio"].iloc[-1]
            index_return = growth[name].iloc[-1]

            c1, c2, c3 = st.columns(3)
            with c1.container(key=f"card_{market}_yours"):
                st.metric("Your return", f"{yours:+.2f}%")
            with c2.container(key=f"card_{market}_index"):
                st.metric(f"{name} return", f"{index_return:+.2f}%")
            with c3.container(key=f"card_{market}_xirr"):
                st.metric("XIRR (yearly)", f"{annual * 100:+.2f}%" if annual is not None else "—")

            st.caption(
                "XIRR is your yearly return, accounting for when each rupee went in. "
                "It appears once your investments are at least 3 months old, because "
                "a yearly rate over a few days or weeks is misleading."
            )

            fig = go.Figure()
            fig.add_trace(go.Scatter(
                x=growth.index, y=growth["Your portfolio"], name="Your portfolio",
                line=dict(color=SIGNAL_BLUE, width=3),
            ))
            fig.add_trace(go.Scatter(
                x=growth.index, y=growth[name], name=name,
                line=dict(color="#C9D2E0", width=2, dash="dash"),
            ))
            fig.update_layout(
                height=460,
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                font_color="#E6EBF2",
                margin=dict(t=10, b=10, l=10, r=10),
                legend=dict(orientation="h", y=1.08),
                xaxis=dict(gridcolor="#13233F"),
                yaxis=dict(gridcolor="#13233F", ticksuffix="%", side="right"),
            )
            st.plotly_chart(fig, key=f"compare_{market}", config={"displayModeBar": False})


current_page = st.query_params.get("page", "portfolio")
# On a stock's own page no pill is lit, so clicking Portfolio takes you back.
on_stock_page = current_page == "portfolio" and "stock" in st.query_params
show_header("stock" if on_stock_page else current_page)

if current_page == "market":
    show_comparison_page(user_email)
    st.stop()


UP = "#4ADE80"
DOWN = "#F87171"
SECTOR_COLOURS = ["#3B82F6", "#93B4F5", "#1E3A8A", "#60A5FA", "#4B5A75", "#2563EB", "#C9D2E0"]


def load_portfolio(user_email: str) -> pd.DataFrame:
    """Build holdings from the saved trades and add the saved live prices (fast)."""
    held = [h for h in build_holdings(user_trades(user_email)).values() if h.quantity > 0]
    rows, missing = [], []
    for h in held:
        try:
            rows.append(value_holding(h, price_of(h.symbol)))
        except Exception:
            missing.append(h.symbol.removesuffix(".NS").removesuffix(".BO"))
    if held and not rows:
        st.error("Live prices aren't available right now. Please try again in a few minutes.")
        st.stop()
    if missing:
        st.warning(f"No live price right now for {', '.join(missing)}, so it's left out of the numbers below.")
    df = pd.DataFrame(rows)
    if not df.empty:
        df["market"] = df["symbol"].apply(lambda s: "India" if is_indian(s) else "US")
    return df


@st.cache_data(ttl=300, show_spinner=False)
def load_rate(pair: str) -> float:
    """A live exchange rate, e.g. USDINR. Raises an error if there isn't one."""
    rate, _ = get_latest_price(f"{pair}=X")
    return rate


def load_usd_inr() -> float | None:
    """Live USD to INR exchange rate, or None if it's not available right now."""
    try:
        return load_rate("USDINR")
    except Exception:
        return None


def session_day(as_of: str) -> date:
    """The trading day a price belongs to, on the exchange's own calendar."""
    if as_of.endswith(" UTC"):
        utc = datetime.strptime(as_of, "%Y-%m-%d %H:%M UTC").replace(tzinfo=timezone.utc)
        return utc.astimezone(ZoneInfo("America/New_York")).date()
    return date.fromisoformat(as_of[:10])


@st.cache_data(ttl=3600, show_spinner=False)
def close_before(symbol: str, day: date) -> float:
    """The last official closing price before the given trading day."""
    closes = yf.Ticker(symbol).history(period="1mo", auto_adjust=False)["Close"].dropna()
    return float(closes[closes.index.date < day].iloc[-1])


def load_previous_close(symbol: str) -> float | None:
    """The official close of the session before the latest price, for today's P&L."""
    try:
        return close_before(symbol, session_day(price_of(symbol)["as_of"]))
    except Exception:
        return None


def load_sector(symbol: str) -> str:
    """A company's sector (e.g. Technology)."""
    return load_info(symbol).get("sector") or "Other"


@st.cache_data(ttl=3600, show_spinner=False)
def saved_search(query: str) -> list[dict]:
    """Search results, remembered for an hour. An empty answer is raised as an error so it
    isn't remembered: Yahoo sometimes answers with nothing when it's busy."""
    results = search_stocks(query)
    if not results:
        raise LookupError(query)
    return results


def find_stocks(query: str) -> list[dict]:
    """Stocks matching what the user typed (an empty list if there are none)."""
    try:
        return saved_search(query.strip().lower())
    except LookupError:
        return []


@st.cache_data(ttl=60, show_spinner=False)
def live_quote(symbol: str) -> dict:
    """Live price for one stock, refreshed every minute."""
    return get_price(symbol)


def kpi_card(label: str, value: str, note: str = "", value_colour: str = "#E6EBF2",
             note_colour: str = MUTED) -> str:
    """One number card: small grey label, big number, a short line under it."""
    return (
        f'<div style="background:{CARD_NAVY};border:1px solid {BORDER};border-radius:14px;'
        f'padding:18px 20px;height:100%;box-sizing:border-box;">'
        f'<div style="font-size:12px;color:{MUTED};">{label}</div>'
        f'<div style="font-size:28px;font-weight:600;margin-top:8px;color:{value_colour};'
        f'font-variant-numeric:tabular-nums;white-space:nowrap;">{value}</div>'
        f'<div style="font-size:12px;color:{note_colour};margin-top:6px;">{note}</div></div>'
    )


def colour_for(number: float) -> str:
    """Green for a gain, red for a loss, grey for no change."""
    number = round(number, 2)
    return UP if number > 0 else DOWN if number < 0 else MUTED


def price_label(as_of: str) -> str:
    """'Official closing price' once the market has shut, 'Live price' while it's trading."""
    fresh = True
    if as_of.endswith(" close"):
        day = date.fromisoformat(as_of.removesuffix(" close"))
        return f"Official closing price · {day.day} {day:%b %Y}"
    if as_of.endswith(" UTC"):  # US prices come with UTC time, so show Indian time instead
        utc = datetime.strptime(as_of, "%Y-%m-%d %H:%M UTC").replace(tzinfo=timezone.utc)
        new_york = utc.astimezone(ZoneInfo("America/New_York"))
        if new_york.hour >= 16:
            return f"Closing price · {new_york.day} {new_york:%b %Y}"
        fresh = datetime.now(timezone.utc) - utc < timedelta(minutes=30)
        when = utc.astimezone(IST)
        as_of = f"{when.day} {when:%b, %I:%M %p} IST"
    return f"{'Live' if fresh else 'Last'} price · as of {as_of}"


def order_summary(price: float, quantity: int, side: str, sign: str) -> str:
    """Price × quantity = what you pay (buy) or receive (sell)."""
    total = price * quantity
    label = "You pay" if side == "BUY" else "You receive"
    row = 'display:flex;justify-content:space-between;font-size:13px;'
    return (
        f'<div style="display:flex;flex-direction:column;gap:10px;border-top:1px solid {BORDER};padding-top:14px;">'
        f'<div style="{row}"><span style="color:{MUTED}">Price</span><span>{money(price, sign)}</span></div>'
        f'<div style="{row}"><span style="color:{MUTED}">Quantity</span><span>× {quantity}</span></div>'
        f'<div style="{row}font-size:17px;font-weight:600;margin-top:4px;"><span>{label}</span>'
        f'<span style="font-variant-numeric:tabular-nums;">{money(total, sign)}</span></div></div>'
    )


def show_recent_trades(user_email: str) -> None:
    """Your trades, newest first."""
    trades = user_trades(user_email)
    with st.container(key="card_recent"):
        st.markdown("**Recent trades**")
        if not trades:
            st.caption("No trades yet.")
            return
        trades = list(reversed(trades))  # the database gives them oldest first
        table = pd.DataFrame({
            "Date": [f"{t.trade_date:%d %b %Y}" for t in trades],
            "Side": [t.side for t in trades],
            "Qty": [t.quantity for t in trades],
            "Price": [money(t.price, "₹" if is_indian(t.symbol) else "$") for t in trades],
            "Stock": [t.symbol for t in trades],
        })
        styled = (
            table.style
            .format({"Qty": "{:g}"})
            .map(lambda v: f"color: {UP if v == 'BUY' else DOWN}; font-weight: 600", subset=["Side"])
        )
        st.dataframe(styled, hide_index=True, width="stretch", height=min(400, 38 + 35 * len(table)))


def show_trade_page(user_email: str) -> None:
    """Search a stock, see its live price, choose Buy or Sell and a quantity, confirm."""
    st.button("← Back to portfolio", on_click=go_to, args=("portfolio",), key="trade_back")
    st.markdown("## Buy or sell")
    if "flash" in st.session_state:
        st.success(st.session_state.pop("flash"))

    left, right = st.columns([1.6, 1], gap="medium")

    chosen = st.session_state.get("trade_symbol")
    with left.container(key="card_search"):
        query = st.text_input(
            "Search any NSE, BSE, NASDAQ or NYSE stock",
            placeholder="e.g. Infosys, Reliance, Apple",
            key="trade_query",
            on_change=reset_quantity,
        )
        if chosen and not query.strip():
            st.caption("Chosen from the stock page. Search above to pick a different stock.")
        if query.strip():
            st.session_state.pop("trade_symbol", None)
            chosen = None
            try:
                matches = find_stocks(query)
            except Exception:
                st.error("Stock search isn't working right now. Please try again in a minute.")
                st.stop()
            if not matches:
                st.warning("No stock found with that name on NSE, BSE, NASDAQ or NYSE.")
            else:
                found = {m["symbol"]: m for m in matches}
                chosen = st.radio(
                    "Results",
                    options=list(found),
                    format_func=lambda s: f"{found[s]['name']}  ·  {s}  ·  {found[s]['exchange']}",
                    label_visibility="collapsed",
                    key="trade_pick",
                    on_change=reset_quantity,
                )

    if chosen is None:
        with right.container(key="card_order_empty"):
            st.markdown("**Your order**")
            st.caption("Search for a stock by its name, then pick it from the list.")
        show_recent_trades(user_email)
        return

    sign = "₹" if is_indian(chosen) else "$"
    short = chosen.removesuffix(".NS").removesuffix(".BO")
    try:
        quote = live_quote(chosen)
    except Exception:
        st.error("Couldn't load the live price for this stock right now. Try again in a minute.")
        return
    price = float(quote["price"])

    holding = build_holdings(user_trades(user_email)).get(chosen)
    if holding and holding.quantity > 0:
        held = f"You hold {holding.quantity:g} share{'' if holding.quantity == 1 else 's'} · avg {money(holding.avg_cost, sign)}"
    else:
        held = "You don't hold this stock yet"

    with left.container(key="card_selected"):
        st.html(
            f'<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap;">'
            f'<div><div style="font-size:18px;font-weight:600;">{escape(load_company_name(chosen))}</div>'
            f'<div style="font-size:12px;color:{MUTED};margin-top:4px;">{chosen} · {exchange_label(chosen)}</div></div>'
            f'<div style="text-align:right;"><div style="font-size:28px;font-weight:600;'
            f'font-variant-numeric:tabular-nums;">{money(price, sign)}</div>'
            f'<div style="font-size:12px;color:{MUTED};margin-top:2px;">{price_label(quote["as_of"])}</div></div></div>'
            f'<div style="font-size:12px;color:{MUTED};margin-top:14px;">{held}</div>'
        )
    with left.container(key="card_trade_chart"):
        owned = holding is not None and holding.quantity > 0
        stock_chart(chosen, holding.avg_cost if owned else None, height=340)

    with right.container(key="card_order"):
        if "trade_side" not in st.session_state:
            st.session_state["trade_side"] = "BUY"
        side = st.segmented_control(
            "Side", ["BUY", "SELL"], format_func={"BUY": "Buy", "SELL": "Sell"}.get,
            required=True, on_change=reset_quantity,
            label_visibility="collapsed", key="trade_side", width="stretch",
        ) or "BUY"
        if st.session_state.pop("trade_done", False) or not st.session_state.get("trade_qty"):
            reset_quantity()
        quantity = int(st.number_input("Quantity", min_value=1, max_value=1_000_000, step=1, key="trade_qty"))
        st.html(order_summary(price, quantity, side, sign))
        action = "Buy" if side == "BUY" else "Sell"
        if st.button(f"{action} {quantity} {short}", key=f"submit_{side}", type="primary", width="stretch"):
            try:
                record_trade(Trade(chosen, side, float(quantity), price, exchange_today(chosen)), user_email)
            except ValueError as error:
                st.error(str(error))
            except Exception:
                st.error("Couldn't save this trade right now. Check Recent trades below before trying again.")
            else:
                st.session_state["flash"] = (
                    f"Done: {action.lower()} {quantity} {short} at {money(price, sign)}, "
                    f"total {money(price * quantity, sign)}."
                )
                st.session_state["trade_done"] = True
                refresh_after_trade()
                st.rerun()
        st.caption("Jarvis records the trade in your tracker at the live price. "
                   "It does not place a real order with a broker.")

    show_recent_trades(user_email)


def performance_chart(growth: pd.DataFrame, index_name: str) -> go.Figure:
    """Your portfolio (solid blue) against the index (dashed grey), in % growth."""
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=growth.index, y=growth["Your portfolio"], name="Your portfolio",
        line=dict(color=SIGNAL_BLUE, width=2.5),
    ))
    fig.add_trace(go.Scatter(
        x=growth.index, y=growth[index_name], name=index_name,
        line=dict(color=MUTED, width=1.6, dash="dash"),
    ))
    fig.update_layout(
        height=300,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font_color="#A3AEC2",
        showlegend=False,
        margin=dict(t=10, b=10, l=0, r=0),
        xaxis=dict(gridcolor="#121A2A", showline=False),
        yaxis=dict(gridcolor="#121A2A", ticksuffix="%", side="right", zeroline=True,
                   zerolinecolor="#22304A"),
        hovermode="x unified",
    )
    return fig


def sector_card(view: pd.DataFrame) -> str:
    """'Where your money is': one stacked bar plus a list of sectors and their share."""
    by_sector = view.groupby("sector")["market_value"].sum().sort_values(ascending=False)
    shares = by_sector / by_sector.sum() * 100
    bar, rows = "", ""
    for i, (sector, share) in enumerate(shares.items()):
        colour = SECTOR_COLOURS[i % len(SECTOR_COLOURS)]
        bar += f'<span style="width:{share:.1f}%;background:{colour};"></span>'
        rows += (
            f'<div style="display:flex;justify-content:space-between;font-size:13px;">'
            f'<span style="display:flex;align-items:center;gap:8px;">'
            f'<span style="width:8px;height:8px;border-radius:2px;background:{colour};"></span>{sector}</span>'
            f'<span style="color:#A3AEC2;font-variant-numeric:tabular-nums;">{share:.0f}%</span></div>'
        )
    return (
        f'<div style="background:{CARD_NAVY};border:1px solid {BORDER};border-radius:14px;padding:20px 22px;">'
        f'<div style="font-size:15px;font-weight:600;">Where your money is</div>'
        f'<div style="display:flex;height:10px;border-radius:5px;overflow:hidden;gap:2px;margin-top:18px;">{bar}</div>'
        f'<div style="display:flex;flex-direction:column;gap:10px;margin-top:18px;">{rows}</div></div>'
    )


def movers_card(view: pd.DataFrame) -> str:
    """Each holding's change since the previous close, best first."""
    rows = ""
    movers = view.dropna(subset=["day_pct"]).round({"day_pct": 1}).sort_values("day_pct", ascending=False)
    for _, row in movers.head(6).iterrows():
        rows += (
            f'<div style="display:flex;justify-content:space-between;padding:11px 0;'
            f'border-bottom:1px solid #141D2E;font-size:13px;">'
            f'<span>{row["short"]}</span><span style="color:{colour_for(row["day_pct"])};font-weight:600;'
            f'font-variant-numeric:tabular-nums;">{pct(row["day_pct"], 1)}</span></div>'
        )
    if not rows:
        rows = f'<div style="color:{MUTED};font-size:13px;padding-top:12px;">No price changes yet today.</div>'
    return (
        f'<div style="background:{CARD_NAVY};border:1px solid {BORDER};border-radius:14px;padding:20px 22px;">'
        f'<div style="display:flex;justify-content:space-between;align-items:center;">'
        f'<span style="font-size:15px;font-weight:600;">Your movers today</span>'
        f'<span style="font-size:11px;color:#6B7891;">vs previous close</span></div>'
        f'<div style="margin-top:6px;">{rows}</div></div>'
    )


def brief_card(view: pd.DataFrame, market: str, sign: str, day_pnl: float,
               growth: pd.DataFrame | None, title: str = "Daily brief") -> str:
    """A short plain-English summary of one market's day, built from the numbers."""
    word = "Indian" if market == "India" else "US"
    if money(day_pnl, sign, 0) == money(0, sign, 0):
        day_pnl = 0
    if day_pnl > 0:
        first = f"Your {word} stocks are up <b style='color:{UP}'>{money(day_pnl, sign, 0)}</b> today"
    elif day_pnl < 0:
        first = f"Your {word} stocks are down <b style='color:{DOWN}'>{money(abs(day_pnl), sign, 0)}</b> today"
    else:
        first = f"Your {word} stocks are flat today"

    movers = view.dropna(subset=["day_pnl"])
    if day_pnl != 0 and not movers.empty:
        movers = movers[movers["day_pnl"] * day_pnl > 0]  # only stocks that moved the same way
        drivers = movers.sort_values("day_pnl", ascending=day_pnl < 0).head(2)["short"].tolist()
        first += ", mostly from " + " and ".join(drivers)
    first += "."

    biggest = view.sort_values("weight", ascending=False).iloc[0]
    second = (
        f" {biggest['short']} is your biggest position at {biggest['weight']:.0f}% of this portfolio"
        + (", so it moves your whole day." if biggest["weight"] >= 30 else ".")
    )

    third = ""
    if growth is not None:
        index_name = BENCHMARKS[market][1]
        gap = growth["Your portfolio"].iloc[-1] - growth[index_name].iloc[-1]
        side = "ahead of" if gap >= 0 else "behind"
        third = (f"Since your first trade you're {side} the {index_name} by "
                 f"{abs(gap):.1f} percentage points.")

    return (
        f'<div style="background:#0B1A36;border:1px solid #1E3A8A;border-radius:14px;padding:20px 24px;">'
        f'<div style="display:flex;justify-content:space-between;align-items:center;">'
        f'<span style="font-size:15px;font-weight:600;">{title}</span>'
        f'<span style="font-size:11px;color:#93B4F5;">{datetime.now(IST):%I:%M %p}</span></div>'
        f'<p style="margin:12px 0 0;font-size:16px;line-height:1.55;">{first}{second}</p>'
        f'<p style="margin:10px 0 0;font-size:14px;line-height:1.55;color:#A3AEC2;">{third}</p></div>'
    )


def show_holdings(view: pd.DataFrame, sign: str) -> None:
    """Clickable holdings list with a weight bar for each stock."""
    table = pd.DataFrame({
        "Stock": view["short"],
        "P&L": view["unrealized_pct"],
        "Price": view["price"],
        "Weight": view["weight"],
    })
    styled = (
        table.style
        .format({"Price": lambda v: money(v, sign), "P&L": lambda v: pct(v, 1)})
        .map(lambda v: f"color: {colour_for(v)}; font-weight: 600", subset=["P&L"])
    )
    event = st.dataframe(
        styled,
        hide_index=True,
        on_select="rerun",
        selection_mode="single-cell",
        width="stretch",
        height=38 + 35 * len(table),
        key=f"holdings_{sign}",
        column_config={
            "Stock": st.column_config.TextColumn(width=105),
            "P&L": st.column_config.TextColumn(width=65),
            "Price": st.column_config.TextColumn(width=90),
            "Weight": st.column_config.ProgressColumn(
                format="%.0f%%", min_value=0, max_value=100, width=85),
        },
    )
    if event.selection.cells:
        st.query_params["stock"] = view.iloc[event.selection.cells[0][0]]["symbol"]
        st.rerun()
    st.caption("Click a holding to open its chart.")


def day_pnl_of(row: pd.Series, trades: list[Trade]) -> float | None:
    """Today's P&L for one holding, or None if we don't know the previous close."""
    if pd.isna(row["prev_close"]):
        return None
    own = [t for t in trades if t.symbol == row["symbol"]]
    return todays_pnl(own, row["price"], row["prev_close"], session_day(row["as_of"]))


def market_view(df: pd.DataFrame, market: str) -> pd.DataFrame:
    """One market's holdings with short names, weights, sectors and today's change, biggest first."""
    view = df[df["market"] == market].copy()
    view["short"] = view["symbol"].str.replace(r"\.(NS|BO)$", "", regex=True)
    view["weight"] = view["market_value"] / view["market_value"].sum() * 100
    view["prev_close"] = pd.to_numeric(view["symbol"].apply(load_previous_close))
    view["sector"] = view["symbol"].apply(load_sector)
    trades = user_trades(user_email)
    view["day_pnl"] = pd.to_numeric(view.apply(day_pnl_of, axis=1, args=(trades,)))
    view["day_pct"] = (view["price"] / view["prev_close"] - 1) * 100
    return view.sort_values("weight", ascending=False).reset_index(drop=True)


# ---------------------------------------------------------------- the stock page

@st.cache_data(ttl=86400, show_spinner=False)
def load_full_info(symbol: str) -> dict:
    """Everything Yahoo knows about a company, remembered for a day.

    Raises an error if Yahoo refuses, because Streamlit never remembers an error.
    """
    info = yf.Ticker(symbol).info or {}
    if not (info.get("longName") or info.get("shortName")):
        raise ValueError(f"Yahoo sent no details for {symbol}")
    return info


@st.cache_data(ttl=900, show_spinner=False)
def load_info(symbol: str) -> dict:
    """Company details. If Yahoo refuses, use its search for the name and sector,
    and try the full details again after 15 minutes."""
    try:
        return load_full_info(symbol)
    except Exception:
        pass
    try:
        for match in yf.Search(symbol, max_results=5).quotes:
            if match.get("symbol") == symbol:
                return {
                    "longName": match.get("longname") or match.get("shortname"),
                    "sector": match.get("sector"),
                }
    except Exception:
        pass
    name = chart_details(yf.Ticker(symbol)).get("longName")
    return {"longName": name} if name else {}


@st.cache_data(ttl=900, show_spinner=False)
def load_stats(symbol: str) -> dict:
    """The numbers for the Fundamentals cards, worked out by us where Yahoo's are missing."""
    info = load_info(symbol)
    ticker = yf.Ticker(symbol)
    shown_in = "INR" if is_indian(symbol) else "USD"
    currency = reported_currency(ticker)
    if currency:
        info = {**info, "statementCurrency": currency}
    if not info.get("marketCap"):
        rate = None
        if currency:
            try:
                rate = 1.0 if currency == shown_in else load_rate(f"{currency}{shown_in}")
            except Exception:
                pass
        return {**info, **backup_stats(ticker, rate)}
    # Yahoo mixes currencies in its yield for companies like Infosys, so we work it out.
    paid, price = dividends_last_year(ticker), info.get("currentPrice")
    if paid is not None and price:
        # Yahoo has no dividend history for some foreign companies (Toyota), only the yield.
        dividend = paid / price if paid else (info.get("dividendYield") or 0) / 100
        info = {**info, "trailingAnnualDividendYield": dividend}
    checked = price_to_book(info, None)
    if checked is None and info.get("priceToBook"):
        try:  # Yahoo's P/B is wrong, so work it out from the balance sheet
            reported_in = currency or info.get("financialCurrency") or shown_in
            rate = 1.0 if reported_in == shown_in else load_rate(f"{reported_in}{shown_in}")
            equity = book_value(ticker.quarterly_balance_sheet)
            checked = price_to_book(info, equity * rate if equity else None)
        except Exception:
            pass
    return {**info, "priceToBook": checked}


@st.cache_data(ttl=3600, show_spinner=False)
def saved_quarters(symbol: str) -> tuple[pd.DataFrame, str | None]:
    """Quarterly results, remembered for an hour. Raises an error if there are none,
    because errors aren't remembered and Yahoo may answer next time."""
    indian = is_indian(symbol)
    stats = load_stats(symbol)
    stmt = yf.Ticker(symbol).quarterly_income_stmt
    shown_in = "INR" if indian else "USD"
    reported_in = stats.get("statementCurrency") or statement_currency(
        stats.get("financialCurrency"), shown_in, stats.get("marketCap"), stmt)
    rate = 1.0 if reported_in == shown_in else load_rate(f"{reported_in}{shown_in}")
    quarters = quarterly_results(stmt, indian, rate, total_shares(stats))
    if quarters.empty:
        raise LookupError(symbol)
    return quarters, None if reported_in == shown_in else reported_in


def load_quarters(symbol: str) -> tuple[pd.DataFrame, str | None]:
    """Past quarterly results, and the currency they were converted from (if any)."""
    try:
        return saved_quarters(symbol)
    except Exception:
        return pd.DataFrame(), None


@st.cache_data(ttl=1800, show_spinner=False)
def saved_news(symbol: str, company: str) -> list[dict]:
    """Last 6 months of news, refreshed every 30 minutes (a failure isn't remembered)."""
    return company_news(symbol, company)


def load_news(symbol: str, company: str) -> list[dict] | None:
    """Last 6 months of news. None means the source isn't answering right now."""
    try:
        return saved_news(symbol, company)
    except Exception:
        return None


def reset_quantity() -> None:
    """Start again from 1 share, so an old quantity is never used by mistake."""
    st.session_state["trade_qty"] = 1


def open_trade_for(symbol: str | None, side: str) -> None:
    """Open the trade page, with a stock already chosen if one is given."""
    if symbol:
        st.session_state["trade_symbol"] = symbol
    else:
        st.session_state.pop("trade_symbol", None)
    st.session_state["trade_side"] = side
    st.session_state["trade_query"] = ""
    reset_quantity()
    go_to("trade")


def stock_chart(symbol: str, avg_cost: float | None, height: int = 470) -> None:
    """Price chart like a trading app: solid candles, volume bars below, no weekend gaps."""
    sign = "₹" if is_indian(symbol) else "$"
    period_col, type_col = st.columns([3, 1.4])
    period_label = period_col.segmented_control(
        "Period", list(PERIODS), default="1Y", required=True, label_visibility="collapsed", key="stock_period",
    ) or "1Y"
    chart_type = type_col.segmented_control(
        "Chart", ["Candles", "Line"], default="Candles", required=True, label_visibility="collapsed",
        key="stock_chart_type", width="stretch",
    ) or "Candles"

    period, interval = PERIODS[period_label]
    try:
        history = load_history(symbol, period, interval).copy()
    except Exception:
        history = pd.DataFrame()
    if history.empty:
        st.info("No chart data available for this period.")
        return
    # Show the exchange's local time and drop the timezone, so the gaps below line up.
    history.index = history.index.tz_localize(None)

    green, red = "#22C55E", "#EF4444"
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.78, 0.22], vertical_spacing=0.03)
    if chart_type == "Candles":
        fig.add_trace(go.Candlestick(
            x=history.index, open=history["Open"], high=history["High"],
            low=history["Low"], close=history["Close"],
            increasing=dict(line=dict(color=green, width=1), fillcolor=green),
            decreasing=dict(line=dict(color=red, width=1), fillcolor=red),
            whiskerwidth=0, name="Price",
        ), row=1, col=1)
    else:
        fig.add_trace(go.Scatter(
            x=history.index, y=history["Close"], mode="lines", name="Close",
            line=dict(color=SIGNAL_BLUE, width=1.6),
        ), row=1, col=1)

    went_up = history["Close"] >= history["Open"]
    fig.add_trace(go.Bar(
        x=history.index, y=history["Volume"], name="Volume", marker_line_width=0,
        marker_color=["rgba(34,197,94,0.45)" if up else "rgba(239,68,68,0.45)" for up in went_up],
        hovertemplate="Volume %{y:,.0f}<extra></extra>",
    ), row=2, col=1)

    if avg_cost:
        fig.add_hline(
            y=avg_cost, row=1, col=1, line_dash="dot", line_color=MUTED, line_width=1,
            annotation_text=f"Your average {money(avg_cost, sign)}",
            annotation_position="top left", annotation_font=dict(color=MUTED, size=11),
        )

    # Daily charts: hide weekends and market holidays, like a real trading app.
    if interval == "1d":
        traded = pd.DatetimeIndex(history.index.normalize().unique())
        every_day = pd.date_range(traded.min(), traded.max(), freq="D")
        closed_days = every_day.difference(traded).strftime("%Y-%m-%d").tolist()
        fig.update_xaxes(rangebreaks=[dict(values=closed_days)])

    fig.update_layout(
        height=height, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font_color="#A3AEC2", showlegend=False, hovermode="x unified", bargap=0.15,
        margin=dict(t=10, b=10, l=0, r=0),
    )
    fig.update_xaxes(rangeslider_visible=False, gridcolor="#121A2A", showspikes=True,
                     spikemode="across", spikecolor="#4B5A75", spikethickness=1, spikedash="dot")
    fig.update_yaxes(gridcolor="#121A2A", side="right")
    fig.update_yaxes(showgrid=False, showticklabels=False, row=2, col=1)
    st.plotly_chart(fig, key="stock_chart", config={"displayModeBar": False})


def position_card(v: dict, sign: str, weight: float | None) -> str:
    """Your shares, average price, invested, value and P&L for this stock."""
    row = "display:flex;justify-content:space-between;font-size:13px;"
    pnl_colour = colour_for(v["unrealized_pnl"])
    lines = [
        ("Shares", f"{v['quantity']:g}"),
        ("Average price", money(v["avg_cost"], sign)),
        ("Invested", money(v["invested"], sign, 0)),
        ("Current value", money(v["market_value"], sign, 0)),
    ]
    body = "".join(
        f'<div style="{row}"><span style="color:{MUTED}">{label}</span>'
        f'<span style="font-variant-numeric:tabular-nums;">{value}</span></div>'
        for label, value in lines
    )
    weight_line = (f'<div style="font-size:12px;color:{MUTED};">{weight:.0f}% of your '
                   f'{"Indian" if sign == "₹" else "US"} portfolio</div>') if weight is not None else ""
    return (
        f'<div style="display:flex;flex-direction:column;gap:14px;">'
        f'<div style="font-size:15px;font-weight:600;">Your position</div>{body}'
        f'<div style="{row}font-size:15px;font-weight:600;border-top:1px solid {BORDER};padding-top:14px;">'
        f'<span>Unrealised P&amp;L</span><span style="color:{pnl_colour};">'
        f'{money(v["unrealized_pnl"], sign, 0, plus=True)} ({pct(v["unrealized_pct"], 1)})</span></div>'
        f'{weight_line}</div>'
    )


def safe_link(url: str) -> str:
    """Only allow normal web links inside our HTML."""
    return escape(url, quote=True) if url.startswith(("https://", "http://")) else "#"


def show_news(symbol: str, company: str) -> None:
    """News tab: every story with its date, source and a link to the original."""
    with st.spinner("Finding news…"):
        items = load_news(symbol, company)
    if items is None:
        st.warning("Couldn't load news right now. Try again in a few minutes.")
        return
    if not items:
        st.info("No news found for this company in the last 6 months.")
        return

    items = sorted(items, key=lambda i: i["published"], reverse=True)
    tags = ["All"] + sorted({item["tag"] for item in items})
    chosen = st.pills("Filter news", tags, default="All", required=True, label_visibility="collapsed",
                      key=f"news_filter_{symbol}") or "All"
    shown = [i for i in items if chosen == "All" or i["tag"] == chosen]

    limit_key = f"news_limit_{symbol}"
    limit = st.session_state.get(limit_key, 15)
    rows = ""
    for item in shown[:limit]:
        source = escape(item["source"])
        rows += (
            f'<article style="display:flex;gap:20px;align-items:flex-start;padding:16px 0;'
            f'border-bottom:1px solid #141D2E;">'
            f'<div style="width:96px;flex-shrink:0;font-size:12px;color:{MUTED};">'
            f'{item["published"].astimezone(IST):%d %b %Y}</div>'
            f'<div style="flex:1;min-width:0;">'
            f'<div style="font-size:12px;"><span style="color:#93B4F5;font-weight:600;">{source}</span>'
            f'<span style="color:#4B5A75;"> · </span><span style="color:{MUTED};">{escape(item["tag"])}</span></div>'
            f'<div style="font-size:15px;font-weight:500;line-height:1.45;margin-top:5px;">'
            f'{escape(item["title"])}</div></div>'
            f'<a href="{safe_link(item["url"])}" target="_blank" rel="noopener noreferrer" '
            f'style="flex-shrink:0;font-size:12px;text-decoration:none;color:#93B4F5;">Read on {source} ↗</a>'
            f'</article>'
        )
    st.html(f"<div>{rows}</div>")

    if len(shown) > limit:
        st.button("Show more news", key=f"more_news_{symbol}",
                  on_click=lambda: st.session_state.update({limit_key: limit + 15}))
    st.caption(f"{len(items)} stories from the last 6 months. "
               "Headlines belong to their publishers; click through to read the full article.")


def plain_number(value: float, sign: str) -> str:
    """Numbers inside the results table (₹ crore with Indian commas, $ million with normal ones)."""
    text = group_indian(round(abs(value))) if sign == "₹" else f"{round(abs(value)):,}"
    return ("−" if value < 0 else "") + text


def show_fundamentals(symbol: str, sign: str) -> None:
    """Fundamentals tab: 8 key ratios, then the last few quarters' results."""
    with st.spinner("Loading company numbers…"):
        info = load_stats(symbol)
        quarters, converted_from = load_quarters(symbol)

    cards = "".join(
        f'<div style="background:{CARD_NAVY};border:1px solid {BORDER};border-radius:12px;padding:14px 16px;">'
        f'<div style="font-size:12px;color:{MUTED};">{label}</div>'
        f'<div style="font-size:19px;font-weight:600;margin-top:6px;font-variant-numeric:tabular-nums;">{value}</div></div>'
        for label, value in key_stats(info, sign)
    )
    st.html(f'<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;">{cards}</div>')

    with st.container(key="card_quarters"):
        unit = "₹ crore" if sign == "₹" else "$ million"
        st.markdown(f"**Quarterly results** <span style='color:{MUTED};font-size:12px;'>· {unit}</span>",
                    unsafe_allow_html=True)
        if quarters.empty:
            st.caption("Quarterly results aren't available for this company.")
            return
        top = quarters["revenue"].max()
        cols = "grid-template-columns:1fr 1.7fr 1fr 0.8fr 0.8fr 0.9fr;gap:0 14px;"
        head = (f'<div style="display:grid;{cols}font-size:11px;color:#6B7891;padding-bottom:8px;'
                f'border-bottom:1px solid {BORDER};"><span>Quarter</span><span>Revenue</span>'
                f'<span style="text-align:right">Net profit</span><span style="text-align:right">Margin</span>'
                f'<span style="text-align:right">EPS</span><span style="text-align:right">Profit YoY</span></div>')
        body = ""
        for _, q in quarters.iterrows():
            bar = max(2, q["revenue"] / top * 100) if top else 0
            margin = f"{q['margin']:.1f}%".replace("-", "−") if pd.notna(q["margin"]) else "—"
            eps = f"{q['eps']:.2f}".replace("-", "−") if pd.notna(q["eps"]) else "—"
            yoy = q["profit_yoy"]
            yoy_html = (f'<span style="color:{colour_for(yoy)};font-weight:600;">{pct(yoy, 1)}</span>'
                        if pd.notna(yoy) else f'<span style="color:{MUTED}">—</span>')
            body += (
                f'<div style="display:grid;{cols}align-items:center;font-size:13px;padding:12px 0;'
                f'border-bottom:1px solid #141D2E;font-variant-numeric:tabular-nums;">'
                f'<span style="font-weight:600;">{q["quarter"]}</span>'
                f'<span style="display:flex;align-items:center;gap:10px;"><span style="flex:1;height:6px;'
                f'background:{BORDER};border-radius:3px;overflow:hidden;"><span style="display:block;height:6px;'
                f'background:{SIGNAL_BLUE};width:{bar:.0f}%;"></span></span>'
                f'<span style="width:80px;text-align:right;">{plain_number(q["revenue"], sign)}</span></span>'
                f'<span style="text-align:right;">{plain_number(q["net_profit"], sign)}</span>'
                f'<span style="text-align:right;color:#A3AEC2;">{margin}</span>'
                f'<span style="text-align:right;">{eps}</span>'
                f'<span style="text-align:right;">{yoy_html}</span></div>'
            )
        st.html(f'<div style="overflow-x:auto;"><div style="min-width:620px;">{head}{body}</div></div>')
        st.caption("From Yahoo Finance, which usually has the last 4–5 quarters. "
                   "Profit YoY compares each quarter with the same quarter a year earlier."
                   + (f" This company reports in {converted_from}; converted at today's rate."
                      if converted_from else ""))


def show_stock_page(symbol: str, user_email: str) -> None:
    """One stock: price, Buy/Sell, chart, your position, then News or Fundamentals."""
    sign = "₹" if is_indian(symbol) else "$"
    short = symbol.removesuffix(".NS").removesuffix(".BO")
    info = load_info(symbol)
    company = info.get("longName") or info.get("shortName") or load_company_name(symbol)

    st.button("← Back to portfolio", on_click=back_to_portfolio, key="stock_back")

    # Funds, currencies and other countries' stocks aren't supported, even if typed in the link.
    if not is_indian(symbol) and not re.fullmatch(r"[A-Z]{1,5}(-[A-Z]{1,2})?", symbol):
        st.warning("Jarvis covers stocks on NSE, BSE, NASDAQ and NYSE. Search for one on the Portfolio page.")
        return

    if not info:  # no name anywhere: either a wrong link or Yahoo is down
        try:
            price_of(symbol)
        except Exception:
            st.warning(f"We couldn't find a stock called {short}. Check the symbol, or try again in a few minutes.")
            return

    head_col, buttons_col = st.columns([3, 1], vertical_alignment="bottom")
    with head_col:
        details = " · ".join(x for x in (short, exchange_label(symbol), info.get("sector")) if x)
        market = "India" if is_indian(symbol) else "US"
        st.html(f'<div style="display:flex;gap:18px;align-items:center;color:{MUTED};font-size:13px;">'
                f'<span>{escape(details)}</span>{market_status(market)}</div>')
        st.markdown(f"## {company}")
        try:
            price = float(price_of(symbol)["price"])
            prev = load_previous_close(symbol)
            change = ""
            if prev:
                diff = price - prev
                change = (f'<span style="font-size:14px;font-weight:600;color:{colour_for(diff)};">'
                          f'{money(diff, sign, plus=True)} ({pct(diff / prev * 100)}) today</span>')
            st.html(f'<div style="display:flex;align-items:baseline;gap:12px;">'
                    f'<span style="font-size:30px;font-weight:600;font-variant-numeric:tabular-nums;">'
                    f'{money(price, sign)}</span>{change}</div>')
            st.caption(price_label(price_of(symbol)["as_of"]))
        except Exception:
            st.warning("Couldn't load the live price right now.")
    with buttons_col:
        buy_col, sell_col = st.columns(2)
        buy_col.button("Buy", key="stock_buy", on_click=open_trade_for, args=(symbol, "BUY"), width="stretch")
        sell_col.button("Sell", key="stock_sell", on_click=open_trade_for, args=(symbol, "SELL"), width="stretch")

    holding = build_holdings(user_trades(user_email)).get(symbol)
    held = holding is not None and holding.quantity > 0
    if held:
        chart_col, position_col = st.columns([2.3, 1], gap="small")
    else:
        chart_col, position_col = st.container(), None

    with chart_col.container(key="card_stock_chart"):
        stock_chart(symbol, holding.avg_cost if held else None)

    if held:
        with position_col.container(key="card_stock_position"):
            try:
                v = value_holding(holding, price_of(symbol))
            except Exception:
                st.caption(f"You hold {holding.quantity:g} share{'' if holding.quantity == 1 else 's'}. The value appears when the price is back.")
            else:
                try:
                    total = sum(
                        value_holding(h, price_of(h.symbol))["market_value"]
                        for h in build_holdings(user_trades(user_email)).values()
                        if h.quantity > 0 and is_indian(h.symbol) == is_indian(symbol)
                    )
                    weight = v["market_value"] / total * 100
                except Exception:
                    weight = None
                st.html(position_card(v, sign, weight))

    tab = st.segmented_control(
        "Details", ["news", "fundamentals"],
        format_func={"news": "News · last 6 months", "fundamentals": "Fundamentals & results"}.get,
        default="news", required=True, label_visibility="collapsed", key="stock_tab",
    ) or "news"
    if tab == "news":
        show_news(symbol, company)
    else:
        show_fundamentals(symbol, sign)

    st.caption(f"[Open {short} on TradingView ↗]({tradingview_url(symbol)})")


selected_stock = st.query_params.get("stock")
if selected_stock:
    show_stock_page(selected_stock.strip().upper(), user_email)
    st.stop()


# ---------------------------------------------------------------- Daily Brief and Health Score

INDICES = {
    "NIFTY 50": "^NSEI",
    "SENSEX": "^BSESN",
    "BANK NIFTY": "^NSEBANK",
    "S&P 500": "^GSPC",
    "NASDAQ": "^IXIC",
}


@st.cache_data(ttl=300, show_spinner=False)
def load_index(symbol: str) -> tuple[float, float]:
    """Latest index level and % change vs the previous close."""
    daily = yf.Ticker(symbol).history(period="5d")["Close"].dropna()
    last, previous = float(daily.iloc[-1]), float(daily.iloc[-2])
    return last, (last - previous) / previous * 100


@st.cache_data(ttl=43200, show_spinner=False)
def load_next_results(symbol: str) -> date | None:
    """The company's next results date, if Yahoo knows it (checked twice a day)."""
    try:
        calendar = yf.Ticker(symbol).calendar
        dates = calendar.get("Earnings Date") if isinstance(calendar, dict) else None
        coming = [d for d in (pd.Timestamp(x).date() for x in dates or []) if d >= today_in_india()]
        return min(coming) if coming else None
    except Exception:
        pass
    return None


def section_title(text: str) -> None:
    st.html(f'<div style="font-size:15px;font-weight:600;margin:18px 0 2px;">{text}</div>')


def show_brief_page(user_email: str) -> None:
    """Markets today, your day in each market, results coming up, and fresh news on your stocks."""
    now = datetime.now(IST)
    st.html(
        f'<div style="display:flex;gap:18px;align-items:center;color:{MUTED};font-size:13px;margin-top:8px;">'
        f'<span>{now:%A}, {now.day} {now:%B} · {now:%I:%M %p}</span>'
        f'{market_status("India")}{market_status("US")}</div>'
    )
    st.markdown("## Daily brief")

    section_title("Markets today")
    for column, (name, symbol) in zip(st.columns(len(INDICES)), INDICES.items()):
        try:
            level, change = load_index(symbol)
            column.html(kpi_card(name, f"{level:,.2f}", pct(change), note_colour=colour_for(change)))
        except Exception:
            column.html(kpi_card(name, "—", "Not available"))

    with st.spinner("Getting live prices…"):
        df = load_portfolio(user_email)
    if df.empty:
        st.info("Buy your first stock to get a brief on your own portfolio.")
        return

    section_title("Your day")
    markets = [m for m in ("India", "US") if (df["market"] == m).any()]
    for column, market in zip(st.columns(len(markets)), markets):
        view = market_view(df, market)
        growth, _ = load_comparison(user_email, market)
        sign = "₹" if market == "India" else "$"
        column.html(brief_card(view, market, sign, view["day_pnl"].sum(skipna=True), growth,
                               title=f"{market} {sign}"))

    section_title("Results coming up")
    with st.spinner("Checking results dates…"):
        upcoming = []
        for symbol in df["symbol"]:
            when = load_next_results(symbol)
            if when is not None and 0 <= (when - now.date()).days <= 45:
                upcoming.append((when, symbol))
    if upcoming:
        rows = "".join(
            f'<div style="display:flex;justify-content:space-between;padding:11px 0;border-bottom:1px solid #141D2E;'
            f'font-size:14px;"><span style="font-weight:600;">{symbol.removesuffix(".NS").removesuffix(".BO")}</span>'
            f'<span style="color:#A3AEC2;">{when:%a}, {when.day} {when:%b %Y} · '
            f'{"today" if when == now.date() else f"in {(when - now.date()).days} days"}</span></div>'
            for when, symbol in sorted(upcoming)
        )
        st.html(f'<div style="background:{CARD_NAVY};border:1px solid {BORDER};border-radius:14px;'
                f'padding:8px 22px 12px;">{rows}</div>')
    else:
        st.caption("None of your companies has announced results in the next 45 days.")

    section_title("News on your stocks · last 3 days")
    usd_inr = load_usd_inr()
    # The rate only decides the order here, so a rough one is fine if the live rate is missing.
    biggest = (df.assign(value_inr=df["market_value"] * df["market"].map({"India": 1.0, "US": usd_inr or 90.0}))
               .sort_values("value_inr", ascending=False)["symbol"].head(6))
    rows = ""
    with st.spinner("Reading today's news on your stocks…"):
        for symbol in biggest:
            info = load_info(symbol)
            company = info.get("longName") or info.get("shortName") or symbol
            items = load_news(symbol, company) or []
            fresh = [i for i in items if i["published"] >= datetime.now(timezone.utc) - timedelta(days=3)]
            for item in sorted(fresh, key=lambda i: i["published"], reverse=True)[:2]:
                source = escape(item["source"])
                rows += (
                    f'<article style="display:flex;gap:18px;align-items:flex-start;padding:14px 0;'
                    f'border-bottom:1px solid #141D2E;">'
                    f'<div style="width:90px;flex-shrink:0;font-size:12px;font-weight:600;">'
                    f'{escape(symbol.removesuffix(".NS").removesuffix(".BO"))}</div>'
                    f'<div style="flex:1;min-width:0;"><div style="font-size:12px;color:#93B4F5;">{source}'
                    f'<span style="color:{MUTED};"> · {item["published"].astimezone(IST):%d %b, %I:%M %p}</span></div>'
                    f'<div style="font-size:15px;line-height:1.45;margin-top:4px;">{escape(item["title"])}</div></div>'
                    f'<a href="{safe_link(item["url"])}" target="_blank" rel="noopener noreferrer" '
                    f'style="flex-shrink:0;font-size:12px;text-decoration:none;color:#93B4F5;">Read ↗</a></article>'
                )
    if rows:
        st.html(f"<div>{rows}</div>")
    else:
        st.caption("No fresh news on your biggest stocks in the last 3 days.")
    st.caption("Index levels and prices may be delayed. For tracking only, not investment advice.")


def score_ring(score: int, colour: str) -> str:
    """A ring that fills up to the score (as an <img>, because st.html removes <svg>)."""
    circumference = 2 * 3.1416 * 52
    filled = circumference * score / 100
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120">'
        f'<circle cx="60" cy="60" r="52" fill="none" stroke="{BORDER}" stroke-width="10"/>'
        f'<circle cx="60" cy="60" r="52" fill="none" stroke="{colour}" stroke-width="10" stroke-linecap="round" '
        f'stroke-dasharray="{filled:.1f} {circumference:.1f}" transform="rotate(-90 60 60)"/></svg>'
    )
    encoded = base64.b64encode(svg.encode()).decode()
    return f'<img src="data:image/svg+xml;base64,{encoded}" alt="" style="width:150px;height:150px;">'


def show_health_page(user_email: str) -> None:
    """A score out of 100 from 6 clear checks, each with what we found and how to improve."""
    st.markdown("## Health score")
    with st.spinner("Checking your portfolio…"):
        df = load_portfolio(user_email)
        if df.empty:
            st.info("Buy your first stock to get a health score.")
            return
        usd_inr = load_usd_inr()
        if usd_inr is None and (df["market"] == "US").any():
            st.warning("The dollar rate isn't available right now, and the score needs it. Try again in a few minutes.")
            return
        df = df.assign(
            value_inr=df["market_value"] * df["market"].map({"India": 1.0, "US": usd_inr}),
            short=df["symbol"].str.replace(r"\.(NS|BO)$", "", regex=True),
            sector=df["symbol"].apply(load_sector),
        )
        total = df["value_inr"].sum()
        share = lambda column: (df.groupby(column)["value_inr"].sum() / total * 100).to_dict()

        gaps, gap_weights = [], []
        for market, market_value in df.groupby("market")["value_inr"].sum().items():
            growth, _ = load_comparison(user_email, market)
            if growth is not None:
                index_name = BENCHMARKS[market][1]
                gaps.append(growth["Your portfolio"].iloc[-1] - growth[index_name].iloc[-1])
                gap_weights.append(market_value)
        gap = sum(g * w for g, w in zip(gaps, gap_weights)) / sum(gap_weights) if gaps else None

        checks = health_checks(
            stock_weights=share("short"),
            sector_weights=share("sector"),
            market_weights=share("market"),
            gap_vs_index=gap,
            weight_in_big_losers=df.loc[df["unrealized_pct"] <= -20, "value_inr"].sum() / total * 100,
        )
    score = total_score(checks)
    label = score_label(score)
    colour = {"Strong": UP, "Fair": SIGNAL_BLUE, "Needs work": "#F59E0B", "Risky": DOWN}[label]

    best_gain = max(checks, key=lambda c: c.max_points - c.points)
    strongest = max(checks, key=lambda c: c.points / c.max_points)
    ring_col, text_col = st.columns([1, 2.4], vertical_alignment="center")
    with ring_col.container(key="card_score"):
        st.html(
            f'<div style="position:relative;width:150px;height:150px;margin:0 auto;">{score_ring(score, colour)}'
            f'<div style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;'
            f'justify-content:center;"><div style="font-size:40px;font-weight:700;">{score}</div>'
            f'<div style="font-size:12px;color:{MUTED};">out of 100</div></div></div>'
            f'<div style="text-align:center;margin-top:10px;font-size:16px;font-weight:600;color:{colour};">{label}</div>'
        )
    with text_col:
        st.html(
            f'<p style="font-size:18px;line-height:1.55;margin:0;">Your strongest area is '
            f'<b>{strongest.name}</b>. The most points you could gain are in '
            f'<b>{best_gain.name}</b>: up to {best_gain.max_points - best_gain.points:.0f} more.</p>'
            f'<p style="font-size:14px;line-height:1.55;color:#A3AEC2;margin:12px 0 0;">'
            f'{escape(best_gain.tip)}</p>'
        )

    cards = ""
    for c in checks:
        fill = c.points / c.max_points * 100
        bar_colour = UP if fill >= 80 else SIGNAL_BLUE if fill >= 50 else "#F59E0B" if fill >= 25 else DOWN
        cards += (
            f'<div style="background:{CARD_NAVY};border:1px solid {BORDER};border-radius:14px;padding:18px 20px;">'
            f'<div style="display:flex;justify-content:space-between;align-items:baseline;">'
            f'<span style="font-size:15px;font-weight:600;">{c.name}</span>'
            f'<span style="font-size:13px;color:#A3AEC2;font-variant-numeric:tabular-nums;">'
            f'{c.points:.0f} / {c.max_points}</span></div>'
            f'<div style="height:6px;background:{BORDER};border-radius:3px;overflow:hidden;margin-top:12px;">'
            f'<div style="height:6px;width:{fill:.0f}%;background:{bar_colour};"></div></div>'
            f'<div style="font-size:14px;margin-top:12px;">{escape(c.finding)}</div>'
            f'<div style="font-size:13px;color:{MUTED};margin-top:6px;line-height:1.5;">{escape(c.tip)}</div></div>'
        )
    st.html(f'<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));'
            f'gap:12px;margin-top:20px;">{cards}</div>')
    st.caption("How it's scored: each check gives full points at a healthy level and zero at a risky one, "
               "using your whole portfolio in rupees. It's a guide to spreading risk, not investment advice.")


if current_page == "brief":
    show_brief_page(user_email)
    st.stop()

if current_page == "health":
    show_health_page(user_email)
    st.stop()


# ---------------------------------------------------------------- the trade page

if current_page == "trade":
    show_trade_page(user_email)
    st.stop()


# ---------------------------------------------------------------- the dashboard page

def open_stock(symbol: str) -> None:
    """Open a stock's own page and empty the search box."""
    st.session_state["home_query"] = ""
    go_to("portfolio")
    st.query_params["stock"] = symbol


def show_search() -> None:
    """Search box on the dashboard: pick a result to open that stock's page."""
    query = st.text_input(
        "Search stocks", placeholder="Search any Indian or US stock, e.g. Infosys, Reliance, Apple",
        label_visibility="collapsed", key="home_query",
    )
    if not query.strip():
        return
    try:
        matches = find_stocks(query)[:6]
    except Exception:
        st.error("Stock search isn't working right now. Please try again in a minute.")
        return
    if not matches:
        st.warning("No stock found with that name on NSE, BSE, NASDAQ or NYSE.")
        return
    for column, match in zip(st.columns(3) * 2, matches):
        column.button(
            f"{match['name']} · {match['exchange']}", key=f"found_{match['symbol']}",
            on_click=open_stock, args=(match["symbol"],), width="stretch",
        )


if not st.session_state.get("market_switch"):
    owned = [h.symbol for h in build_holdings(user_trades(user_email)).values() if h.quantity > 0]
    only_us = bool(owned) and not any(is_indian(symbol) for symbol in owned)
    st.session_state["market_switch"] = "US" if only_us else "India"
else:
    # Set it again on every run, so the switch is lit when you come back from another page.
    st.session_state["market_switch"] = st.session_state["market_switch"]

greeting_col, switch_col = st.columns([4, 1], vertical_alignment="bottom")
with greeting_col:
    show_greeting()

show_search()

if "flash" in st.session_state:
    st.success(st.session_state.pop("flash"))

with st.spinner("Getting live prices…"):
    df = load_portfolio(user_email)
if df.empty:
    st.html(kpi_card("Your portfolio", money(0, "₹", 0), "Buy your first stock to get started."))
    st.button("Buy your first stock", type="primary", on_click=open_trade_for, args=(None, "BUY"))
    st.stop()

market = switch_col.segmented_control(
    "Market",
    options=["India", "US"],
    format_func={"India": "India ₹", "US": "US $"}.get,
    label_visibility="collapsed",
    key="market_switch",
    required=True,
    persist_state="session",
    width="stretch",
) or "India"
sign = "₹" if market == "India" else "$"

if not (df["market"] == market).any():
    word, example = ("Indian", "Infosys") if market == "India" else ("US", "Apple")
    st.html(kpi_card(f"{word} portfolio", money(0, sign, 0),
                     f"You don't own any {word} stocks yet. Search above, e.g. {example}, to add your first one."))
    st.button("Buy a US stock" if market == "US" else "Buy an Indian stock",
              type="primary", on_click=open_trade_for, args=(None, "BUY"))
    st.stop()

with st.spinner("Checking today's moves…"):
    view = market_view(df, market)

invested = view["invested"].sum()
value_now = view["market_value"].sum()
unrealised = view["unrealized_pnl"].sum()
day_pnl = view["day_pnl"].sum(skipna=True)
yesterday_value = value_now - day_pnl
growth, _ = load_comparison(user_email, market)
index_name = BENCHMARKS[market][1]

# Row 1: the key numbers
c1, c2, c3, c4 = st.columns(4)
c1.html(kpi_card("Portfolio value", money(value_now, sign, 0), f"Invested {money(invested, sign, 0)}"))
c2.html(kpi_card(
    "Today's P&L", money(day_pnl, sign, 0, plus=True),
    f"{pct(day_pnl / yesterday_value * 100 if yesterday_value else 0)} today",
    colour_for(day_pnl), colour_for(day_pnl),
))
c3.html(kpi_card(
    "Unrealised P&L", money(unrealised, sign, 0, plus=True),
    f"{pct(unrealised / invested * 100 if invested else 0)} overall",
    colour_for(unrealised), colour_for(unrealised),
))
if growth is not None:
    yours, theirs = growth["Your portfolio"].iloc[-1], growth[index_name].iloc[-1]
    gap = yours - theirs
    c4.html(kpi_card(
        f"vs {index_name}", pct(gap, 1),
        f"You {pct(yours, 1)} · {index_name} {pct(theirs, 1)}", colour_for(gap),
    ))
else:
    c4.html(kpi_card(f"vs {index_name}", "—", "Needs about a week of history"))

# Row 2: performance chart and holdings
chart_col, holdings_col = st.columns([1.7, 1], gap="small")
with chart_col.container(key="card_performance"):
    st.markdown("**Performance vs benchmark**")
    if growth is None:
        st.caption("The comparison appears once your investments have about a week of trading days.")
    else:
        st.html(
            f'<div style="display:flex;gap:18px;font-size:12px;color:#A3AEC2;">'
            f'<span><span style="color:{SIGNAL_BLUE}">━</span> Your portfolio '
            f'<b style="color:{colour_for(yours)}">{pct(yours, 1)}</b></span>'
            f'<span><span style="color:{MUTED}">╌</span> {index_name} '
            f'<b style="color:{colour_for(theirs)}">{pct(theirs, 1)}</b></span></div>'
        )
        st.plotly_chart(performance_chart(growth, index_name), key="performance_chart",
                        config={"displayModeBar": False})
with holdings_col.container(key="card_holdings"):
    title_col, button_col = st.columns([2, 1], vertical_alignment="center")
    title_col.markdown("**Holdings**")
    button_col.button("Buy / Sell", key="open_trade", on_click=open_trade_for, args=(None, "BUY"), width="stretch")
    show_holdings(view, sign)

# Row 3: sectors, movers, brief
s_col, m_col, b_col = st.columns([1, 1, 1.6], gap="small")
s_col.html(sector_card(view))
m_col.html(movers_card(view))
b_col.html(brief_card(view, market, sign, day_pnl, growth))

# Footer: the whole portfolio in rupees, actions
usd_inr = load_usd_inr()
note = "Prices refresh every 5 minutes."
if usd_inr is not None:
    total_inr = (
        df.loc[df["market"] == "India", "market_value"].sum()
        + df.loc[df["market"] == "US", "market_value"].sum() * usd_inr
    )
    note = (f"Everything together: {money(total_inr, '₹', 0)} across India and US "
            f"(1 USD = ₹{usd_inr:.2f}). {note}")
st.caption(note)
if st.button("Refresh prices"):
    for saved in (price_of, live_quote, load_rate, load_history, load_index, compare_with_index):
        saved.clear()  # company details and news change slowly, so keep those
    st.rerun()
