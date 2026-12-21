from datetime import date, datetime, timedelta, timezone

import pandas as pd
import streamlit as st
import yfinance as yf
import base64
import plotly.graph_objects as go

from portfolio_tracker.db import DEMO_EMAIL, create_tables, list_trades, load_trades
from portfolio_tracker.market_data import get_price, is_indian, search_stocks
from portfolio_tracker.portfolio import Trade, build_holdings, value_holding
from portfolio_tracker.prices import get_latest_price
from portfolio_tracker.services import record_trade
from pathlib import Path
from portfolio_tracker.analytics import portfolio_vs_benchmark, xirr
import portfolio_tracker.analytics as analytics
from portfolio_tracker.styles import inject_styles
from portfolio_tracker.formatting import money, pct

st.set_page_config(page_title="Jarvis", page_icon="📈", layout="wide")
inject_styles()

@st.cache_resource(show_spinner=False)
def init_database() -> bool:
    """Create or upgrade the database tables once, when the app starts."""
    create_tables()
    return True


init_database()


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
    load_comparison.clear()

NAVY = "#0B1F3A"
CARD_NAVY = "#0E1524"
BORDER = "#1C2638"
MUTED = "#8A96AD"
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


def show_landing() -> None:
    """The intro page visitors see before signing in."""
    st.html(
        f"""
        <div style="background:linear-gradient(135deg, {CARD_NAVY} 0%, {BRAND_BLUE} 100%);
                    padding:64px 56px; border-radius:16px; margin-bottom:28px;">
            {logo_html(48)}
            <div style="color:#FFFFFF; font-size:52px; font-weight:700; line-height:1.1; margin-top:28px;">
                Your portfolio.<br>Intelligently tracked.
            </div>
            <div style="color:{SOFT_TEXT}; font-size:19px; margin-top:20px; max-width:640px;">
                Indian and US stocks in one calm, clear view, with live prices and honest profit and loss.
            </div>
        </div>
        """
    )

    google_col, demo_col, _ = st.columns([1.4, 1, 3])
    google_col.button("Continue with Google", type="primary", on_click=st.login, key="landing_login")
    demo_col.button("Try the demo", on_click=start_demo)

    st.markdown("")
    features = [
        ("Live prices", "Prices from NSE, BSE, NASDAQ and NYSE, updated through the trading day."),
        ("Two markets, kept apart", "Indian and US holdings side by side, each in its own currency, plus one view in rupees."),
        ("Private by default", "Sign in with Google. Your trades are visible only to you."),
    ]
    for column, (title, text) in zip(st.columns(3), features):
        with column.container(border=True):
            st.markdown(f"#### {title}")
            st.write(text)

    st.markdown("#### How it works")
    steps = [
        ("1", "Sign in", "One click with your Google account."),
        ("2", "Place orders", "Search any stock by name and buy or sell at the live price."),
        ("3", "Watch it live", "See your holdings, value and profit update with the market."),
    ]
    for column, (number, title, text) in zip(st.columns(3), steps):
        column.markdown(f"**{number} · {title}**")
        column.caption(text)

    st.divider()
    st.caption(
        "Built by Sainyam Bansal · Prices may be delayed · "
        "For tracking only, not investment advice · [Privacy policy](/?page=privacy)"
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
    return yf.Ticker(symbol).history(period=period, interval=interval)


@st.cache_data(ttl=86400, show_spinner=False)
def load_company_name(symbol: str) -> str:
    """The company's full name, remembered for a day."""
    try:
        info = yf.Ticker(symbol).info
        return info.get("longName") or info.get("shortName") or symbol
    except Exception:
        return symbol


def exchange_label(symbol: str) -> str:
    if symbol.endswith(".NS"):
        return "NSE"
    if symbol.endswith(".BO"):
        return "BSE"
    return "US"


def tradingview_url(symbol: str) -> str:
    """Link to the stock's page on TradingView's website."""
    if symbol.endswith(".NS"):
        return f"https://www.tradingview.com/symbols/NSE-{symbol[:-3]}/"
    if symbol.endswith(".BO"):
        return f"https://www.tradingview.com/symbols/BSE-{symbol[:-3]}/"
    return f"https://www.tradingview.com/symbols/{symbol}/"


def back_to_portfolio() -> None:
    """Leave the stock page and clear the table selection."""
    st.query_params.clear()
    for key in ("holdings_₹", "holdings_$"):
        st.session_state.pop(key, None)


def show_stock_page(symbol: str, user_email: str) -> None:
    """A dedicated page for one stock: price, your position and a chart."""
    sign = "₹" if is_indian(symbol) else "$"

    st.button("← Back to portfolio", on_click=back_to_portfolio)
    st.markdown(f"## {load_company_name(symbol)}")
    st.caption(f"{symbol} · {exchange_label(symbol)}")

    try:
        quote = get_price(symbol)
        st.metric("Price", f"{sign}{quote['price']:,.2f}")
        st.caption(f"As of {quote['as_of']}")
    except Exception:
        st.warning("Couldn't load the live price right now.")

    holding = build_holdings(user_trades(user_email)).get(symbol)
    if holding and holding.quantity > 0:
        v = value_holding(holding, price_of(symbol))
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Your quantity", f"{v['quantity']:g}")
        c2.metric("Avg cost", f"{sign}{v['avg_cost']:,.2f}")
        c3.metric("Invested", f"{sign}{v['invested']:,.2f}")
        c4.metric(
            "Unrealised P&L",
            f"{sign}{v['unrealized_pnl']:,.2f}",
            f"{v['unrealized_pct']:+.2f}%",
        )

    period_col, type_col = st.columns([3, 1])
    period_label = period_col.radio("Period", list(PERIODS), index=3, horizontal=True)
    chart_type = type_col.radio("Chart", ["Candles", "Line"], horizontal=True)

    period, interval = PERIODS[period_label]
    history = load_history(symbol, period, interval)
    if history.empty:
        st.info("No chart data available for this period.")
    else:
        if chart_type == "Candles":
            trace = go.Candlestick(
                x=history.index,
                open=history["Open"], high=history["High"],
                low=history["Low"], close=history["Close"],
                increasing_line_color="#22C55E", decreasing_line_color="#EF4444",
                name=symbol,
            )
        else:
            trace = go.Scatter(
                x=history.index, y=history["Close"], mode="lines",
                line=dict(color=SIGNAL_BLUE, width=2), name=symbol,
            )
        fig = go.Figure(trace)
        fig.update_layout(
            height=520,
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font_color="#E6EBF2",
            xaxis_rangeslider_visible=False,
            margin=dict(t=10, b=10, l=10, r=10),
            xaxis=dict(gridcolor="#13233F"),
            yaxis=dict(gridcolor="#13233F", side="right"),
        )
        st.plotly_chart(fig)

    st.markdown(f"[Open {symbol} on TradingView ↗]({tradingview_url(symbol)})")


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
    for key in ("holdings_₹", "holdings_$"):
        st.session_state.pop(key, None)


def show_header(current: str) -> None:
    """Top bar: logo on the left, page pills in the middle, account menu on the right."""
    logo_col, nav_col, account_col = st.columns([1.2, 3, 1.2], vertical_alignment="center")
    logo_col.html(logo_html(26))

    labels = dict(NAV_ITEMS)
    with nav_col:
        choice = st.segmented_control(
            "Pages",
            options=list(labels),
            format_func=labels.get,
            default=current if current in labels else None,
            label_visibility="collapsed",
            key=f"nav_{current}",
        )
    if choice and choice != current:
        go_to(choice)
        st.rerun()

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


def market_status() -> str:
    """NSE is open 9:15 to 15:30 IST, Monday to Friday (holidays not counted)."""
    now = datetime.now(IST)
    minutes = now.hour * 60 + now.minute
    is_open = now.weekday() < 5 and 9 * 60 + 15 <= minutes <= 15 * 60 + 30
    dot = "#22C55E" if is_open else "#64748B"
    word = "open" if is_open else "closed"
    return (
        f'<span style="display:inline-flex;align-items:center;gap:8px;color:{MUTED};font-size:13px;">'
        f'<span style="width:8px;height:8px;border-radius:50%;background:{dot};"></span>NSE {word}</span>'
    )


def show_greeting() -> None:
    """Date and market status, then a time-of-day greeting with the user's first name."""
    now = datetime.now(IST)
    part = "morning" if now.hour < 12 else "afternoon" if now.hour < 17 else "evening"
    name = ""
    if st.user.is_logged_in and st.user.name:
        name = ", " + st.user.name.split()[0]
    st.html(
        f'<div style="display:flex;gap:18px;align-items:center;color:{MUTED};font-size:13px;margin-top:8px;">'
        f'<span>{now:%A}, {now.day} {now:%B}</span>{market_status()}</div>'
    )
    st.markdown(f"## Good {part}{name}")


@st.cache_data(ttl=1800, show_spinner=False)
def load_comparison(user_email: str, market: str):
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
    cashflows.append((date.today(), current_value))
    first_trade = min(t.trade_date for t in trades)
    annual = xirr(cashflows) if (date.today() - first_trade).days >= 90 else None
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
                    "Not enough history yet. The comparison appears once your "
                    "investments have about a week of trading days."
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

            gap = yours - index_return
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
            st.plotly_chart(fig, key=f"compare_{market}")


current_page = st.query_params.get("page", "portfolio")
show_header(current_page)

selected_stock = st.query_params.get("stock")
if selected_stock:
    show_stock_page(selected_stock, user_email)
    st.stop()

if current_page == "market":
    show_comparison_page(user_email)
    st.stop()

if current_page in ("brief", "health"):
    st.info("Coming soon. This page arrives in Week 3.")
    st.stop()

UP = "#4ADE80"
DOWN = "#F87171"
SECTOR_COLOURS = ["#3B82F6", "#93B4F5", "#1E3A8A", "#60A5FA", "#4B5A75", "#2563EB", "#C9D2E0"]


def load_portfolio(user_email: str) -> pd.DataFrame:
    """Build holdings from the saved trades and add the saved live prices (fast)."""
    holdings = build_holdings(user_trades(user_email))
    df = pd.DataFrame([
        value_holding(h, price_of(h.symbol) if h.quantity > 0 else None)
        for h in holdings.values()
    ])
    if not df.empty:
        df["market"] = df["symbol"].apply(lambda s: "India" if is_indian(s) else "US")
    return df[df["quantity"] > 0] if not df.empty else df


@st.cache_data(ttl=300, show_spinner=False)
def load_usd_inr() -> float:
    """Live USD to INR exchange rate."""
    rate, _ = get_latest_price("USDINR=X")
    return rate


@st.cache_data(ttl=300, show_spinner=False)
def load_previous_close(symbol: str) -> float | None:
    """The closing price of the session before the latest one, for today's P&L."""
    try:
        return float(yf.Ticker(symbol).fast_info["previousClose"])
    except Exception:
        return None


@st.cache_data(ttl=86400, show_spinner=False)
def load_sector(symbol: str) -> str:
    """A company's sector (e.g. Technology), remembered for a day."""
    try:
        return yf.Ticker(symbol).info.get("sector") or "Other"
    except Exception:
        return "Other"


@st.cache_data(ttl=3600, show_spinner=False)
def find_stocks(query: str) -> list[dict]:
    """Search results, remembered for an hour."""
    return search_stocks(query)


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
    return UP if number > 0 else DOWN if number < 0 else MUTED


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
    """Your latest trades, newest first, with a way to delete one."""
    trades = list_trades(user_email)
    with st.container(key="card_recent"):
        st.markdown("**Recent trades**")
        if not trades:
            st.caption("No trades yet.")
            return
        trades = sorted(trades, key=lambda t: (t["trade_date"], t["id"]), reverse=True)
        table = pd.DataFrame({
            "Date": [f"{t['trade_date']:%d %b %Y}" for t in trades],
            "Side": [t["side"] for t in trades],
            "Qty": [float(t["quantity"]) for t in trades],
            "Price": [money(float(t["price"]), "₹" if is_indian(t["symbol"]) else "$") for t in trades],
            "Stock": [t["symbol"] for t in trades],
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

    chosen = None
    with left.container(key="card_search"):
        query = st.text_input(
            "Search any NSE, BSE, NASDAQ or NYSE stock",
            placeholder="e.g. Infosys, Reliance, Apple",
            key="trade_query",
        )
        if query.strip():
            matches = find_stocks(query)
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
        held = f"You hold {holding.quantity:g} shares · avg {money(holding.avg_cost, sign)}"
    else:
        held = "You don't hold this stock yet"

    with left.container(key="card_selected"):
        st.html(
            f'<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap;">'
            f'<div><div style="font-size:18px;font-weight:600;">{load_company_name(chosen)}</div>'
            f'<div style="font-size:12px;color:{MUTED};margin-top:4px;">{chosen} · {exchange_label(chosen)}</div></div>'
            f'<div style="text-align:right;"><div style="font-size:28px;font-weight:600;'
            f'font-variant-numeric:tabular-nums;">{money(price, sign)}</div>'
            f'<div style="font-size:12px;color:{MUTED};margin-top:2px;">Live price · as of {quote["as_of"]}</div></div></div>'
            f'<div style="font-size:12px;color:{MUTED};margin-top:14px;">{held}</div>'
        )

    with right.container(key="card_order"):
        side = st.segmented_control(
            "Side", ["BUY", "SELL"], format_func={"BUY": "Buy", "SELL": "Sell"}.get,
            default="BUY", label_visibility="collapsed", key="trade_side", width="stretch",
        ) or "BUY"
        quantity = int(st.number_input("Quantity", min_value=1, step=1, value=1, key="trade_qty"))
        st.html(order_summary(price, quantity, side, sign))
        action = "Buy" if side == "BUY" else "Sell"
        if st.button(f"{action} {quantity} {short}", key=f"submit_{side}", type="primary", width="stretch"):
            try:
                record_trade(Trade(chosen, side, float(quantity), price, date.today()), user_email)
            except ValueError as error:
                st.error(str(error))
            else:
                st.session_state["flash"] = (
                    f"Done: {action.lower()} {quantity} {short} at {money(price, sign)}, "
                    f"total {money(price * quantity, sign)}."
                )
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
    movers = view.dropna(subset=["day_pct"]).sort_values("day_pct", ascending=False)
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
               growth: pd.DataFrame | None) -> str:
    """A short plain-English summary built from the numbers (the full Daily Brief comes in Step 6)."""
    word = "Indian" if market == "India" else "US"
    if day_pnl > 0:
        first = f"Your {word} stocks are up <b style='color:{UP}'>{money(day_pnl, sign, 0)}</b> today"
    elif day_pnl < 0:
        first = f"Your {word} stocks are down <b style='color:{DOWN}'>{money(abs(day_pnl), sign, 0)}</b> today"
    else:
        first = f"Your {word} stocks are flat today"

    movers = view.dropna(subset=["day_pnl"])
    if day_pnl != 0 and not movers.empty:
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
        f'<span style="font-size:15px;font-weight:600;">Daily brief</span>'
        f'<span style="font-size:11px;color:#93B4F5;">{datetime.now(IST):%I:%M %p}</span></div>'
        f'<p style="margin:12px 0 0;font-size:16px;line-height:1.55;">{first}{second}</p>'
        f'<p style="margin:10px 0 0;font-size:14px;line-height:1.55;color:#A3AEC2;">{third}</p></div>'
    )


def show_holdings(view: pd.DataFrame, sign: str) -> None:
    """Clickable holdings list with a weight bar for each stock."""
    table = pd.DataFrame({
        "Stock": view["short"],
        "Price": view["price"],
        "Weight": view["weight"],
        "P&L": view["unrealized_pct"],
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
        selection_mode="single-row",
        key=f"holdings_{sign}",
        column_config={
            "Stock": st.column_config.TextColumn(width="small"),
            "Price": st.column_config.TextColumn(width="small"),
            "Weight": st.column_config.ProgressColumn(
                format="%.0f%%", min_value=0, max_value=100, width="small"),
            "P&L": st.column_config.TextColumn(width="small"),
        },
        width="stretch",
    )
    if event.selection.rows:
        st.query_params["stock"] = view.iloc[event.selection.rows[0]]["symbol"]
        st.rerun()
    st.caption("Click a holding to open its chart.")


# ---------------------------------------------------------------- the trade page

if current_page == "trade":
    show_trade_page(user_email)
    st.stop()


# ---------------------------------------------------------------- the dashboard page

greeting_col, switch_col = st.columns([4, 1], vertical_alignment="bottom")
with greeting_col:
    show_greeting()

if "flash" in st.session_state:
    st.success(st.session_state.pop("flash"))

with st.spinner("Getting live prices…"):
    df = load_portfolio(user_email)
if df.empty:
    st.html(kpi_card("Your portfolio", money(0, "₹", 0), "Buy your first stock to get started."))
    st.button("Buy your first stock", type="primary", on_click=go_to, args=("trade",))
    st.stop()

markets = [m for m in ("India", "US") if (df["market"] == m).any()]
market = switch_col.segmented_control(
    "Market",
    options=markets,
    format_func={"India": "India ₹", "US": "US $"}.get,
    default=markets[0],
    label_visibility="collapsed",
    key="market_switch",
    width="stretch",
) or markets[0]
sign = "₹" if market == "India" else "$"

view = df[df["market"] == market].copy()
view["short"] = view["symbol"].str.replace(r"\.(NS|BO)$", "", regex=True)
view["weight"] = view["market_value"] / view["market_value"].sum() * 100
with st.spinner("Checking today's moves…"):
    view["prev_close"] = view["symbol"].apply(load_previous_close)
    view["sector"] = view["symbol"].apply(load_sector)
view["day_pnl"] = (view["price"] - view["prev_close"]) * view["quantity"]
view["day_pct"] = (view["price"] / view["prev_close"] - 1) * 100
view = view.sort_values("weight", ascending=False).reset_index(drop=True)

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
        st.plotly_chart(performance_chart(growth, index_name), key="performance_chart")
with holdings_col.container(key="card_holdings"):
    title_col, button_col = st.columns([2, 1], vertical_alignment="center")
    title_col.markdown("**Holdings**")
    button_col.button("Buy / Sell", key="open_trade", on_click=go_to, args=("trade",), width="stretch")
    show_holdings(view, sign)

# Row 3: sectors, movers, brief
s_col, m_col, b_col = st.columns([1, 1, 1.6], gap="small")
s_col.html(sector_card(view))
m_col.html(movers_card(view))
b_col.html(brief_card(view, market, sign, day_pnl, growth))

# Footer: the whole portfolio in rupees, actions
usd_inr = load_usd_inr()
total_inr = (
    df.loc[df["market"] == "India", "market_value"].sum()
    + df.loc[df["market"] == "US", "market_value"].sum() * usd_inr
)
st.caption(
    f"Everything together: {money(total_inr, '₹', 0)} across India and US "
    f"(1 USD = ₹{usd_inr:.2f}). Prices refresh every 5 minutes."
)
if st.button("Refresh prices"):
    st.cache_data.clear()
    st.rerun()