import pandas as pd
import streamlit as st
import yfinance as yf

from portfolio_tracker.db import load_trades
from portfolio_tracker.market_data import is_indian
from portfolio_tracker.portfolio import build_holdings, value_holding
from portfolio_tracker.prices import get_latest_price

st.set_page_config(page_title="Jarvis", page_icon="📈", layout="wide")

NAVY = "#0B1F3A"
SOFT_TEXT = "#C9D2E0"

st.markdown(
    f"""
    <div style="background:{NAVY}; padding:20px 28px; border-radius:12px; margin-bottom:20px;">
        <span style="color:#FFFFFF; font-size:30px; font-weight:700; letter-spacing:2px;">
            JARVIS
        </span>
        <span style="color:{SOFT_TEXT}; font-size:15px; margin-left:14px;">
            Your portfolio, live.
        </span>
    </div>
    """,
    unsafe_allow_html=True,
)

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


st.markdown("##### Markets today")
index_columns = st.columns(len(INDICES))
for column, (name, symbol) in zip(index_columns, INDICES.items()):
    with column.container(border=True):
        try:
            level, change = load_index(symbol)
            st.metric(name, f"{level:,.2f}", f"{change:+.2f}%")
        except Exception:
            st.metric(name, "—")

@st.cache_data(ttl=300)
def load_portfolio() -> pd.DataFrame:
    """Build holdings from the database and add live prices."""
    holdings = build_holdings(load_trades())
    df = pd.DataFrame([value_holding(h) for h in holdings.values()])
    if not df.empty:
        df["market"] = df["symbol"].apply(lambda s: "India" if is_indian(s) else "US")
    return df


@st.cache_data(ttl=300)
def load_usd_inr() -> float:
    """Live USD to INR exchange rate."""
    rate, _ = get_latest_price("USDINR=X")
    return rate


def show_totals(invested: float, value_now: float, total_pnl: float, sign: str) -> None:
    """Three summary cards in one currency."""
    pnl_pct = total_pnl / invested * 100 if invested else 0.0
    col1, col2, col3 = st.columns(3)
    with col1.container(border=True):
        st.metric("Invested", f"{sign}{invested:,.2f}")
    with col2.container(border=True):
        st.metric("Current value", f"{sign}{value_now:,.2f}")
    with col3.container(border=True):
        st.metric("Total P&L", f"{sign}{total_pnl:,.2f}", f"{pnl_pct:+.2f}%")


st.markdown("##### Your portfolio")
if st.button("🔄 Refresh prices"):
    st.cache_data.clear()

df = load_portfolio()
if df.empty:
    st.info("No trades yet. Add your first trade to get started.")
    st.stop()

usd_inr = load_usd_inr()
india = df[df["market"] == "India"]
us = df[df["market"] == "US"]

show_totals(
    india["invested"].sum() + us["invested"].sum() * usd_inr,
    india["market_value"].sum() + us["market_value"].sum() * usd_inr,
    india["total_pnl"].sum() + us["total_pnl"].sum() * usd_inr,
    "₹",
)
st.caption(f"US holdings converted at 1 USD = ₹{usd_inr:.2f} · Prices refresh every 5 minutes")

DEEP_BLUE = "#1E3A8A"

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
    "realized_pnl": "Realised P&L",
    "total_pnl": "Total P&L",
}


def show_market(df_market: pd.DataFrame, sign: str) -> None:
    """One market's summary cards, holdings table and allocation chart."""
    if df_market.empty:
        st.info("No holdings in this market yet.")
        return

    show_totals(
        df_market["invested"].sum(),
        df_market["market_value"].sum(),
        df_market["total_pnl"].sum(),
        sign,
    )

    st.markdown("**Holdings**")
    table = df_market[list(COLUMN_NAMES)].rename(columns=COLUMN_NAMES)
    st.dataframe(table, hide_index=True)

    st.markdown(f"**Allocation ({sign})**")
    st.bar_chart(df_market.set_index("symbol")["market_value"], color=DEEP_BLUE)


st.markdown("")
tab_india, tab_us = st.tabs(["STOCKS (₹)", "US STOCKS ($)"])
with tab_india:
    show_market(india, "₹")
with tab_us:
    show_market(us, "$")