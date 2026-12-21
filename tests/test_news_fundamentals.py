from datetime import date

import pandas as pd
import pytest

from portfolio_tracker.fundamentals import key_stats, quarter_label, quarterly_results
from portfolio_tracker.news import clean_company_name, mentions_company, parse_finnhub, parse_google_rss, tag_for,_tidy

RSS = """<rss><channel>
<item><title>Reliance Q2 results: net profit rises 9% - The Economic Times</title>
<link>https://news.google.com/rss/articles/abc</link>
<pubDate>Fri, 16 Oct 2026 12:30:00 GMT</pubDate>
<source url="https://economictimes.indiatimes.com">The Economic Times</source></item>
<item><title>Old story - Mint</title><link>https://x</link>
<pubDate>Mon, 05 Jan 2026 10:00:00 GMT</pubDate><source url="https://livemint.com">Mint</source></item>
</channel></rss>"""


def test_clean_company_name():
    assert clean_company_name("Reliance Industries Limited") == "Reliance Industries"
    assert clean_company_name("Apple Inc.") == "Apple"


def test_tags():
    assert tag_for("Infosys Q3 profit beats estimates") == "Results"
    assert tag_for("Brokerage raises target price on TCS") == "Analysts"
    assert tag_for("Company opens new office") == "Company news"


def test_google_rss_keeps_source_and_drops_old_news():
    items = parse_google_rss(RSS, since=date(2026, 6, 23))
    assert len(items) == 1
    assert items[0]["source"] == "The Economic Times"
    assert items[0]["title"] == "Reliance Q2 results: net profit rises 9%"
    assert items[0]["tag"] == "Results"


def test_finnhub_parse():
    items = parse_finnhub([{"headline": "Apple unveils chip", "source": "Reuters",
                            "url": "https://r.com/a", "datetime": 1797000000}])
    assert items[0]["source"] == "Reuters" and items[0]["published"].year == 2026


def test_quarter_labels():
    assert quarter_label(pd.Timestamp("2026-09-30"), indian=True) == "Q2 FY27"
    assert quarter_label(pd.Timestamp("2027-03-31"), indian=True) == "Q4 FY27"
    assert quarter_label(pd.Timestamp("2026-09-30"), indian=False) == "Sep 2026"


def test_quarterly_results_crore_margin_and_yoy():
    dates = pd.to_datetime(["2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"])
    stmt = pd.DataFrame(
        [[2.0e12, 2.1e12, 2.2e12, 2.3e12, 2.5e12],
         [1.0e11, 1.1e11, 1.2e11, 1.3e11, 1.2e11],
         [10, 11, 12, 13, 12]],
        index=["Total Revenue", "Net Income", "Diluted EPS"], columns=dates,
    )
    table = quarterly_results(stmt, indian=True)
    latest = table.iloc[0]
    assert latest["quarter"] == "Q2 FY27"
    assert latest["revenue"] == pytest.approx(250000)       # ₹2.5 lakh crore = 2,50,000 crore
    assert latest["margin"] == pytest.approx(4.8)
    assert latest["profit_yoy"] == pytest.approx(20.0)      # 1.2e11 vs 1.0e11 a year earlier
    assert pd.isna(table.iloc[1]["profit_yoy"])             # no quarter a year before that one


def test_key_stats_formats_and_missing():
    stats = dict(key_stats({"marketCap": 1.69e13, "debtToEquity": 41.2, "returnOnEquity": 0.094}, "₹"))
    assert stats["Market cap"] == "₹16.90 lakh cr"
    assert stats["Debt / equity"] == "0.41"
    assert stats["Return on equity"] == "9.4%"
    assert stats["P/E ratio"] == "—"



def test_only_news_that_names_the_company():
    words = ["AAPL", "Apple"]
    assert mentions_company("Apple's new iPhone sells out", words)
    assert mentions_company("AAPL hits record high", words)
    assert not mentions_company("Early Netflix Investor Believes This $9 Healthcare Stock Could 10X", words)
    assert not mentions_company("Pineapple prices rise", words)

    

def test_price_prediction_pages_are_dropped():
    from datetime import datetime, timezone
    when = datetime(2026, 12, 20, tzinfo=timezone.utc)
    items = [
        {"title": "Tata Chemicals Limited Stock Price Prediction: Today, Tomorrow, Next Week", "published": when},
        {"title": "Tata Power stock falls 4.7% as Singapore court dismisses Kleros challenge", "published": when},
    ]
    kept = _tidy(items, 10)
    assert [i["title"] for i in kept] == [items[1]["title"]]