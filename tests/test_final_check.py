"""Tests for the bugs found in the final check before launch."""

from datetime import date, datetime, timedelta, timezone

import pandas as pd
import pytest

from portfolio_tracker import news, prices
from portfolio_tracker.fundamentals import (
    key_stats, price_to_book, quarterly_results, ratios_from_statements, reported_currency,
    reports_in_dollars, statement_currency, total_shares,
)
from portfolio_tracker.news import headline_words, mentions_company
from portfolio_tracker.portfolio import Trade, todays_pnl

DATES = pd.to_datetime(["2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"])
# Like Infosys: about 5.1 billion US dollars of sales a quarter
DOLLARS = pd.DataFrame([[5.10e9, 5.04e9, 5.08e9, 5.14e9], [0.75e9, 0.92e9, 0.82e9, 0.82e9]],
                       index=["Total Revenue", "Net Income"], columns=DATES)


def test_dollar_results_are_converted_to_crore_rupees():
    latest = quarterly_results(DOLLARS, indian=True, rate=93.5, shares=4.05e9).iloc[0]
    assert latest["revenue"] == pytest.approx(48059)             # ₹ crore, not 514
    assert latest["margin"] == pytest.approx(0.82 / 5.14 * 100)  # a ratio, so it doesn't change
    assert latest["eps"] == pytest.approx(0.82e9 * 93.5 / 4.05e9)


def test_dollar_reporting_is_recognised_without_yahoos_help():
    assert reports_in_dollars(4.41e12, DOLLARS)                  # ₹4.41 lakh crore vs $20bn
    assert not reports_in_dollars(4.41e12, DOLLARS * 93.5)       # the same company in rupees
    assert not reports_in_dollars(None, DOLLARS)


@pytest.mark.parametrize("symbol, name, headline, wanted", [
    ("RELIANCE.NS", "Reliance Industries Limited", "Premier to RIL: 4 renewable stocks", True),
    ("RELIANCE.NS", "Reliance Industries Limited", "Hattrick leads United Patni Industries to a win", False),
    ("SBIN.NS", "State Bank of India", "SBI raises lending rates", True),
    ("SBIN.NS", "State Bank of India", "State polls: what to expect", False),
    ("LT.NS", "Larsen & Toubro Limited", "L&T wins metro order", True),
    ("TATACHEM.NS", "Tata Chemicals Limited", "Tata Steel cuts output", False),
    ("TATACHEM.NS", "Tata Chemicals Limited", "Tata Chemicals to expand in Mithapur", True),
])
def test_headlines_must_name_the_company(symbol, name, headline, wanted):
    assert news.mentions_company(headline, news.headline_words(symbol, name)) is wanted


def test_news_covers_all_six_months(monkeypatch):
    parts = news.windows()
    assert parts[0][1] == date.today()
    assert (date.today() - parts[-1][0]).days >= 180
    assert all(newer[0] == older[1] for newer, older in zip(parts, parts[1:]))

    class Reply:
        text = ""
        def raise_for_status(self): pass

    monkeypatch.setattr(news.requests, "get", lambda *a, **k: Reply())
    # Each part of the 6 months returns 100 stories, as it does for a big company.
    monkeypatch.setattr(news, "parse_google_rss", lambda text, since: [
        {"title": f"Infosys story {since} {i}", "source": "S", "url": "", "tag": "Company news",
         "published": datetime(since.year, since.month, since.day, tzinfo=timezone.utc) + timedelta(hours=i)}
        for i in range(100)])
    items = news.google_news("INFY.NS", "Infosys Limited")
    assert len(items) == 60
    assert (items[0]["published"] - items[-1]["published"]).days > 100


def test_empty_last_candle_is_skipped(monkeypatch):
    days = pd.to_datetime(["2026-12-24", "2026-12-28"]).tz_localize("Asia/Kolkata")

    class Ticker:
        def __init__(self, symbol): pass
        def history(self, period, interval="1d"):
            if interval == "1m":
                return pd.DataFrame({"Close": []})
            return pd.DataFrame({"Close": [100.0, float("nan")]}, index=days)

    monkeypatch.setattr(prices.yf, "Ticker", Ticker)
    assert prices.get_latest_price("X.NS") == (100.0, "2026-12-24 close")


def test_profit_yoy_uses_the_same_quarter_when_one_is_missing():
    # Like Reliance: Yahoo has no Sep 2025 quarter
    dates = pd.to_datetime(["2025-06-30", "2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"])
    stmt = pd.DataFrame([[2.4e12, 2.6e12, 2.9e12, 3.1e12, 3.3e12],
                         [26994e7, 18645e7, 16971e7, 20946e7, 25548e7]],
                        index=["Total Revenue", "Net Income"], columns=dates)
    table = quarterly_results(stmt, indian=True).set_index("quarter")
    assert pd.isna(table.loc["Q2 FY27", "profit_yoy"])                      # nothing to compare with
    assert table.loc["Q1 FY27", "profit_yoy"] == pytest.approx(-22.4, abs=0.05)


def test_stock_data_pages_are_not_news():
    assert news.NOT_NEWS.search("Apollo Hospitals Enterprise Limited Market Cap – NSE:APOLLOHOSP")
    assert news.NOT_NEWS.search("Apollo Hospitals Enterprise Ltd – Share Price, Fundamentals & Ratios")
    assert not news.NOT_NEWS.search("Reliance market cap crosses Rs 17 lakh crore")


# ---- found by checking 36 real companies on the live site

def _statement(revenue, profit, dates=("2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30")):
    return pd.DataFrame([[revenue] * len(dates), [profit] * len(dates)],
                        index=["Total Revenue", "Net Income"], columns=pd.to_datetime(list(dates)))


def test_rupee_statements_are_not_converted_twice():
    hcltech = _statement(3.5e11, 5e10)   # labelled USD by Yahoo, but already in rupees
    infosys = _statement(5.1e9, 8.2e8)   # really in dollars
    assert statement_currency("USD", "INR", 3.79e12, hcltech) == "INR"
    assert statement_currency("USD", "INR", 4.41e12, infosys) == "USD"
    assert statement_currency("TWD", "USD", 1.78e12, hcltech) == "TWD"
    assert statement_currency(None, "USD", None, None) == "USD"


def test_eps_counts_every_share_class():
    alphabet = {"marketCap": 3.52e12, "currentPrice": 288.0, "sharesOutstanding": 5.88e9}
    row = quarterly_results(_statement(127.6e9, 26.468e9), False, 1.0, total_shares(alphabet)).iloc[0]
    assert row["eps"] == pytest.approx(2.17, abs=0.01)


def test_eps_of_another_share_class_is_replaced():
    stmt = _statement(117e9, 22.1e9)
    stmt.loc["Diluted EPS"] = 15376.0    # Berkshire's class A, 1,500 times class B
    assert quarterly_results(stmt, False, 1.0, 2.157e9).iloc[0]["eps"] == pytest.approx(10.25, abs=0.01)


def test_wrong_price_to_book_is_replaced():
    toyota = {"priceToBook": 17.4, "trailingPE": 10.0, "returnOnEquity": 0.116, "marketCap": 257e9}
    assert price_to_book(toyota, 240e9) == pytest.approx(257 / 240)
    assert price_to_book(toyota, None) is None
    assert price_to_book({**toyota, "priceToBook": 1.1}, None) == 1.1
    assert price_to_book({"priceToBook": 3.3}, None) == 3.3     # a loss-maker can't be checked


def test_money_in_the_ratio_cards():
    cards = dict(key_stats({"trailingEps": -0.9, "fiftyTwoWeekLow": 115190, "fiftyTwoWeekHigh": 155205,
                            "trailingPE": float("nan"), "returnOnEquity": -0.023}, "₹"))
    assert cards["EPS (last 12 months)"] == "−₹0.90"
    assert cards["52-week range"] == "₹1,15,190 – ₹1,55,205"
    assert cards["P/E ratio"] == "—"
    assert cards["Return on equity"] == "−2.3%"


def test_shares_bought_today_count_from_the_price_paid():
    today, before = date(2026, 12, 29), date(2026, 12, 1)
    old, new = Trade("X.NS", "BUY", 10, 90, before), Trade("X.NS", "BUY", 5, 108, today)
    assert todays_pnl([new], 110, 100, today) == pytest.approx(10)
    assert todays_pnl([old, new], 110, 100, today) == pytest.approx(10 * 10 + 5 * 2)
    assert todays_pnl([old, new, Trade("X.NS", "SELL", 12, 109, today)], 110, 100, today) == pytest.approx(3 * 2)


def test_company_names_in_headlines():
    assert mentions_company("Adani Ports wins a contract",
                            headline_words("ADANIPORTS.NS", "Adani Ports and Special Economic Zone Limited"))
    assert mentions_company("Disney raises its dividend", headline_words("DIS", "The Walt Disney Company"))
    ford = headline_words("F", "Ford Motor Company")
    assert mentions_company("Ford recalls trucks", ford)
    assert not mentions_company("Vitamin F and your skin", ford)
    assert not mentions_company("I have no idea what to buy", headline_words("IDEA.NS", "Vodafone Idea Limited"))
    assert not mentions_company("Reliance Industries posts a record profit",
                                headline_words("RPOWER.NS", "Reliance Power Limited"))


# ---- found by testing 30 more companies while Yahoo refused its company details

class FakeTicker:
    """Just enough of a yfinance Ticker for these tests."""
    ticker = "TM"

    def __init__(self, answer=None, intraday=None, daily=None):
        self._data, self._answer = self, answer
        self._intraday, self._daily = intraday, daily

    def get_raw_json(self, url, params=None):
        return self._answer

    def get_history_metadata(self):
        return {"regularMarketPrice": 1399.9}

    def history(self, period=None, interval=None, **options):
        return self._intraday if interval else self._daily


def test_currency_is_read_from_the_numbers():
    answer = {"timeseries": {"result": [
        {"meta": {"type": ["quarterlyTotalRevenue"]}},
        {"meta": {"type": ["quarterlyNetIncome"]},
         "quarterlyNetIncome": [None, {"asOfDate": "2026-09-30", "currencyCode": "JPY"}]},
    ]}}
    assert reported_currency(FakeTicker(answer)) == "JPY"
    assert reported_currency(FakeTicker({"unexpected": 1})) is None


def test_backup_ratios_use_the_real_currency():
    toyota = _statement(12.9e12, 0.99e12)          # yen
    balance = pd.DataFrame([[37.4e12]], index=["Stockholders Equity"], columns=[pd.Timestamp("2026-09-30")])
    out = ratios_from_statements(219.0, 1.174e9, toyota, balance, rate=0.0062)
    assert out["trailingPE"] == pytest.approx(10.5, abs=0.2)
    assert out["priceToBook"] == pytest.approx(1.11, abs=0.02)


def test_todays_close_is_used_when_the_daily_row_is_missing(monkeypatch):
    minute = pd.DataFrame({"Close": [1391.8]}, index=pd.DatetimeIndex(["2026-12-29 15:29"], tz="Asia/Kolkata"))
    daily = pd.DataFrame({"Close": [1410.0, None]},
                         index=pd.DatetimeIndex(["2026-12-28", "2026-12-29"], tz="Asia/Kolkata"))
    monkeypatch.setattr(prices.yf, "Ticker", lambda symbol: FakeTicker(None, minute, daily))
    monkeypatch.setattr(prices.pd.Timestamp, "now", classmethod(
        lambda cls, tz=None: pd.Timestamp("2026-12-30 00:15", tz=tz)), raising=False)
    assert prices.get_latest_price("HCLTECH.NS") == (1399.9, "2026-12-29 close")
