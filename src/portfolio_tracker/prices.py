from datetime import time

import pandas as pd
import yfinance as yf

LIVE_WINDOW = pd.Timedelta(minutes=20)
CLOSING_TIME = {"Asia/Kolkata": time(15, 30), "America/New_York": time(16, 0)}


def chart_details(ticker) -> dict:
    """What Yahoo's chart feed says about a stock: name, latest price, 52-week range.

    It keeps working when Yahoo refuses its bigger "company details" request.
    """
    try:
        return dict(ticker.get_history_metadata() or {})
    except Exception:
        return {}


def full_history(symbol: str, **options) -> pd.DataFrame:
    """Price history adjusted for splits but not dividends, like TradingView.

    Yahoo often has only a few weeks for BSE. The same company's NSE prices are almost
    identical, so use those when they go back further.
    """
    history = yf.Ticker(symbol).history(auto_adjust=False, **options)
    if symbol.endswith(".BO"):
        try:
            nse = yf.Ticker(symbol[:-3] + ".NS").history(auto_adjust=False, **options)
            if len(nse) > len(history) * 1.5:
                return nse
        except Exception:
            pass
    return history


def get_latest_price(symbol: str) -> tuple[float, str]:
    """Return the latest price and its timestamp.

    While the market is open, use the latest 1-minute candle.
    After the market closes, use the official daily closing price.
    """
    ticker = yf.Ticker(symbol)

    intraday = ticker.history(period="1d", interval="1m").dropna(subset=["Close"])
    if not intraday.empty:
        last_time = intraday.index[-1]
        now = pd.Timestamp.now(tz=last_time.tz)
        # Small companies may not trade for an hour, but today's last trade is still the
        # right price while the market is open.
        closes_at = CLOSING_TIME.get(str(last_time.tz))
        still_open = closes_at and now.date() == last_time.date() and now.time() < closes_at
        if now - last_time < LIVE_WINDOW or still_open:
            return float(intraday["Close"].iloc[-1]), last_time.strftime("%Y-%m-%d %H:%M %Z")

    daily = ticker.history(period="5d").dropna(subset=["Close"])

    # Some nights Yahoo leaves today's row empty in the daily prices for hours.
    if not intraday.empty and (daily.empty or intraday.index[-1].date() > daily.index[-1].date()):
        price = chart_details(ticker).get("regularMarketPrice") or intraday["Close"].iloc[-1]
        return float(price), f"{intraday.index[-1]:%Y-%m-%d} close"

    if daily.empty:
        raise ValueError(f"No price data found for {symbol}")
    close_date = daily.index[-1].strftime("%Y-%m-%d")
    return float(daily["Close"].iloc[-1]), f"{close_date} close"


if __name__ == "__main__":
    for symbol in ["AAPL", "RELIANCE.NS"]:
        price, when = get_latest_price(symbol)
        print(f"{symbol}: {price:.2f}  (as of {when})")
