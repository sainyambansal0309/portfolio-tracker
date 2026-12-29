"""Tests for the bugs found in the final check before launch."""

from datetime import date, datetime, timedelta, timezone

import pandas as pd
import pytest

from portfolio_tracker import news, prices
from portfolio_tracker.fundamentals import quarterly_results, reports_in_dollars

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
