from datetime import date, datetime, timedelta, timezone

import pandas as pd
import streamlit as st
import yfinance as yf
import base64
import plotly.express as px
import plotly.graph_objects as go

from portfolio_tracker.db import DEMO_EMAIL, create_tables, list_trades, load_trades
from portfolio_tracker.market_data import get_price, is_indian, search_stocks
from portfolio_tracker.portfolio import Trade, build_holdings, value_holding
from portfolio_tracker.prices import get_latest_price
from portfolio_tracker.services import TradeNotFoundError, record_trade, remove_trade
from pathlib import Path
from portfolio_tracker.analytics import portfolio_vs_benchmark, xirr
from portfolio_tracker.styles import inject_styles

st.set_page_config(page_title="Jarvis", page_icon="📈", layout="wide")
inject_styles()

@st.cache_resource
def init_database() -> bool:
    """Create or upgrade the database tables once, when the app starts."""
    create_tables()
    return True


init_database()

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
You can delete your trades at any time under Manage trades. To delete all your data, email {PRIVACY_CONTACT}.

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


@st.cache_data(ttl=300)
def load_history(symbol: str, period: str, interval: str) -> pd.DataFrame:
    """Price history for the chart, refreshed every 5 minutes."""
    return yf.Ticker(symbol).history(period=period, interval=interval)


@st.cache_data(ttl=86400)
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

    holding = build_holdings(load_trades(user_email)).get(symbol)
    if holding and holding.quantity > 0:
        v = value_holding(holding)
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
            default=current,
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
    """Date, a time-of-day greeting with the user's first name, and the market status."""
    now = datetime.now(IST)
    part = "morning" if now.hour < 12 else "afternoon" if now.hour < 17 else "evening"
    if st.user.is_logged_in:
        name = (st.user.name or "").split()[0] or "there"
    else:
        name = "there"
    text_col, status_col = st.columns([4, 1], vertical_alignment="bottom")
    with text_col:
        st.caption(f"{now:%A}, {now.day} {now:%B}")
        st.markdown(f"## Good {part}, {name}")
    status_col.html(f'<div style="text-align:right;padding-bottom:14px;">{market_status()}</div>')


@st.cache_data(ttl=1800)
def load_comparison(user_email: str, market: str):
    """Growth vs the index, plus XIRR, for one market's trades."""
    trades = [
        t for t in load_trades(user_email)
        if is_indian(t.symbol) == (market == "India")
    ]
    if not trades:
        return None, None

    benchmark_symbol, benchmark_name = BENCHMARKS[market]
    growth = portfolio_vs_benchmark(trades, benchmark_symbol, benchmark_name)

    current_value = sum(
        value_holding(h)["market_value"]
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

INDICES = {
    "NIFTY 50": "^NSEI",
    "SENSEX": "^BSESN",
    "BANK NIFTY": "^NSEBANK",
    "S&P 500": "^GSPC",
    "NASDAQ": "^IXIC",
}


@st.cache_data(ttl=300)
def load_index(symbol: str) -> tuple[float, float]:
    """Latest index level and % change vs the previous close."""
    daily = yf.Ticker(symbol).history(period="5d")
    last = float(daily["Close"].iloc[-1])
    previous = float(daily["Close"].iloc[-2])
    return last, (last - previous) / previous * 100


show_greeting()

st.markdown("##### Markets today")
index_columns = st.columns(len(INDICES))
for column, (name, symbol) in zip(index_columns, INDICES.items()):
    with column.container(key=f"card_index_{symbol}"):
        try:
            level, change = load_index(symbol)
            st.metric(name, f"{level:,.2f}", f"{change:+.2f}%")
        except Exception:
            st.metric(name, "—")

@st.cache_data(ttl=300)
def load_portfolio(user_email: str) -> pd.DataFrame:
    """Build holdings from the database and add live prices."""
    holdings = build_holdings(load_trades(user_email))
    df = pd.DataFrame([value_holding(h) for h in holdings.values()])
    if not df.empty:
        df["market"] = df["symbol"].apply(lambda s: "India" if is_indian(s) else "US")
    return df[df["quantity"] > 0] if not df.empty else df


@st.cache_data(ttl=300)
def load_usd_inr() -> float:
    """Live USD to INR exchange rate."""
    rate, _ = get_latest_price("USDINR=X")
    return rate


def show_totals(invested: float, value_now: float, total_pnl: float, sign: str, name: str) -> None:
    """Three summary cards in one currency. `name` keeps each set of cards unique."""
    pnl_pct = total_pnl / invested * 100 if invested else 0.0
    col1, col2, col3 = st.columns(3)
    with col1.container(key=f"card_{name}_invested"):
        st.metric("Invested", f"{sign}{invested:,.2f}")
    with col2.container(key=f"card_{name}_value"):
        st.metric("Current value", f"{sign}{value_now:,.2f}")
    with col3.container(key=f"card_{name}_pnl"):
        st.metric("Unrealised P&L", f"{sign}{total_pnl:,.2f}", f"{pnl_pct:+.2f}%")


st.markdown("##### Your portfolio")
if st.button("Refresh prices"):
    st.cache_data.clear()

@st.cache_data(ttl=3600)
def find_stocks(query: str) -> list[dict]:
    """Search results, remembered for an hour."""
    return search_stocks(query)


@st.cache_data(ttl=60)
def live_quote(symbol: str) -> dict:
    """Live price for one stock, refreshed every minute."""
    return get_price(symbol)


if "flash" in st.session_state:
    st.success(st.session_state.pop("flash"))

with st.expander("Buy / Sell or delete a trade"):
    add_tab, delete_tab = st.tabs(["Buy / Sell", "Delete a trade"])

    with add_tab:
        query = st.text_input("Search for a stock", placeholder="e.g. Infosys, Reliance, Apple")

        if query.strip():
            matches = find_stocks(query)
            if not matches:
                st.warning("No stock found with that name on NSE, BSE, NASDAQ or NYSE.")
            else:
                options = {m["symbol"]: f"{m['name']} · {m['symbol']} · {m['exchange']}" for m in matches}
                chosen = st.selectbox("Choose the stock", options=list(options), format_func=options.get)

                quote = live_quote(chosen)
                sign = "₹" if is_indian(chosen) else "$"
                st.metric("Live price", f"{sign}{quote['price']:,.2f}")
                st.caption(f"As of {quote['as_of']}")

                with st.form("place_order", clear_on_submit=True):
                    c1, c2 = st.columns(2)
                    side = c1.selectbox("Buy / Sell", ["BUY", "SELL"])
                    quantity = c2.number_input("Quantity", min_value=1, step=1)
                    placed = st.form_submit_button("Place order", type="primary")

                if placed:
                    try:
                        trade_id = record_trade(
                            Trade(chosen, side, float(quantity), quote["price"], date.today()),
                            user_email,
                        )    
                        
                    except ValueError as error:
                        st.error(str(error))
                    else:
                        st.session_state["flash"] = (
                            f"Order placed: {side} {quantity} {chosen} "
                            f"@ {sign}{quote['price']:,.2f} (trade #{trade_id})"
                        )
                        st.cache_data.clear()
                        st.rerun()

    with delete_tab:
        trades = list_trades(user_email)
        if not trades:
            st.info("No trades to delete yet.")
        else:
            labels = {
                t["id"]: f"#{t['id']} · {t['side']} {t['quantity']:g} {t['symbol']} "
                         f"@ {t['price']:,.2f} on {t['trade_date']}"
                for t in trades
            }
            with st.form("delete_trade"):
                chosen_id = st.selectbox("Choose a trade", options=list(labels), format_func=labels.get)
                deleted = st.form_submit_button("Delete trade")

            if deleted:
                try:
                    remove_trade(chosen_id, user_email)
                except (ValueError, TradeNotFoundError) as error:
                    st.error(str(error))
                else:
                    st.session_state["flash"] = f"Trade #{chosen_id} deleted."
                    st.cache_data.clear()
                    st.rerun()

df = load_portfolio(user_email)
if df.empty:
    st.info("Your portfolio is empty. Open 'Buy / Sell or delete a trade' above to place your first order.")
    st.stop()

usd_inr = load_usd_inr()
india = df[df["market"] == "India"]
us = df[df["market"] == "US"]

show_totals(
    india["invested"].sum() + us["invested"].sum() * usd_inr,
    india["market_value"].sum() + us["market_value"].sum() * usd_inr,
    india["unrealized_pnl"].sum() + us["unrealized_pnl"].sum() * usd_inr,
    "₹",
    "overall",
)
st.caption(f"US holdings converted at 1 USD = ₹{usd_inr:.2f} · Prices refresh every 5 minutes")

CHART_COLOURS = ["#3B82F6", "#1E3A8A", "#60A5FA", "#93C5FD", "#2563EB", "#C9D2E0", "#64748B"]


@st.cache_data(ttl=86400)
def load_sector(symbol: str) -> str:
    """A company's sector (e.g. Technology), remembered for a day."""
    try:
        return yf.Ticker(symbol).info.get("sector") or "Other"
    except Exception:
        return "Other"


def donut(data: pd.DataFrame, names: str, title: str) -> None:
    """A donut chart of portfolio value (in rupees), grouped by one column."""
    fig = px.pie(
        data, names=names, values="value_inr", hole=0.6,
        title=title, color_discrete_sequence=CHART_COLOURS,
    )
    fig.update_traces(
        textinfo="percent",
        hovertemplate="%{label}: ₹%{value:,.0f}<extra></extra>",
    )
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        font_color="#E6EBF2",
        legend=dict(orientation="h", y=-0.1),
        margin=dict(t=50, b=10, l=10, r=10),
    )
    st.plotly_chart(fig)


st.markdown("##### Where your money is")
allocation_df = df.copy()
allocation_df["value_inr"] = allocation_df["market_value"] * allocation_df["market"].map(
    {"India": 1.0, "US": usd_inr}
)
allocation_df["sector"] = allocation_df["symbol"].apply(load_sector)

stock_col, sector_col, market_col = st.columns(3)
with stock_col:
    donut(allocation_df, "symbol", "By stock")
with sector_col:
    donut(allocation_df, "sector", "By sector")
with market_col:
    donut(allocation_df, "market", "India vs US")

DEEP_BLUE = "#3B82F6"

COLUMN_NAMES = {
    "symbol": "Stock",
    "quantity": "Qty",
    "avg_cost": "Avg cost",
    "price": "Price",
    "as_of": "As of",
    "invested": "Invested",
    "market_value": "Value",
    "unrealized_pnl": "Unrealised P&L",
    "unrealized_pct": "Unrealised %",
    
}


def show_market(df_market: pd.DataFrame, sign: str) -> None:
    """One market's summary cards, holdings table and allocation chart."""
    if df_market.empty:
        st.info("No holdings in this market yet.")
        return

    show_totals(
        df_market["invested"].sum(),
        df_market["market_value"].sum(),
        df_market["unrealized_pnl"].sum(),
        sign,
        "india" if sign == "₹" else "us",
    )

    st.markdown("**Holdings**")
    table = df_market[list(COLUMN_NAMES)].rename(columns=COLUMN_NAMES)
    event = st.dataframe(
        table,
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
        key=f"holdings_{sign}",
    )
    if event.selection.rows:
        st.query_params["stock"] = df_market.iloc[event.selection.rows[0]]["symbol"]
        st.rerun()
    st.caption("Click a holding to open its chart.")

    st.markdown(f"**Allocation ({sign})**")
    st.bar_chart(df_market.set_index("symbol")["market_value"], color=DEEP_BLUE)


st.markdown("")
tab_india, tab_us = st.tabs(["STOCKS (₹)", "US STOCKS ($)"])
with tab_india:
    show_market(india, "₹")
with tab_us:
    show_market(us, "$")