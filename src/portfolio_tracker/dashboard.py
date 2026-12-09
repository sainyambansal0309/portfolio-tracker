import streamlit as st
import yfinance as yf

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