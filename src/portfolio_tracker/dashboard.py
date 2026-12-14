from datetime import date

import pandas as pd
import streamlit as st
import yfinance as yf

from portfolio_tracker.db import list_trades, load_trades
from portfolio_tracker.market_data import get_price, is_indian, search_stocks
from portfolio_tracker.portfolio import Trade, build_holdings, value_holding
from portfolio_tracker.prices import get_latest_price
from portfolio_tracker.services import TradeNotFoundError, record_trade, remove_trade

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
if not st.user.is_logged_in:
    with st.container(border=True):
        st.markdown("### Welcome to Jarvis")
        st.write(
            "Track your Indian and US stocks in one place, "
            "with live prices and clear profit and loss."
        )
        st.button("Continue with Google", type="primary", on_click=st.login)
    st.stop()

user_email = st.user.email
user_col, logout_col = st.columns([5, 1])
user_col.caption(f"Signed in as **{st.user.name}** · {user_email}")
logout_col.button("Log out", on_click=st.logout)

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


def show_totals(invested: float, value_now: float, total_pnl: float, sign: str) -> None:
    """Three summary cards in one currency."""
    pnl_pct = total_pnl / invested * 100 if invested else 0.0
    col1, col2, col3 = st.columns(3)
    with col1.container(border=True):
        st.metric("Invested", f"{sign}{invested:,.2f}")
    with col2.container(border=True):
        st.metric("Current value", f"{sign}{value_now:,.2f}")
    with col3.container(border=True):
        st.metric("Unrealised P&L", f"{sign}{total_pnl:,.2f}", f"{pnl_pct:+.2f}%")


st.markdown("##### Your portfolio")
if st.button("🔄 Refresh prices"):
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

with st.expander("✏️ Manage trades"):
    add_tab, delete_tab = st.tabs(["Buy / Sell", "Delete a trade"])

    with add_tab:
        query = st.text_input("🔍 Search for a stock", placeholder="e.g. Infosys, Reliance, Apple")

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
                    remove_trade(chosen_id)
                except (ValueError, TradeNotFoundError) as error:
                    st.error(str(error))
                else:
                    st.session_state["flash"] = f"Trade #{chosen_id} deleted."
                    st.cache_data.clear()
                    st.rerun()

df = load_portfolio(user_email)
if df.empty:
    st.info("Your portfolio is empty. Open ✏️ Manage trades above to place your first order.")
    st.stop()

usd_inr = load_usd_inr()
india = df[df["market"] == "India"]
us = df[df["market"] == "US"]

show_totals(
    india["invested"].sum() + us["invested"].sum() * usd_inr,
    india["market_value"].sum() + us["market_value"].sum() * usd_inr,
    india["unrealized_pnl"].sum() + us["unrealized_pnl"].sum() * usd_inr,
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