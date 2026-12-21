"""Company news from the last 6 months, with the name of each source.

Indian stocks: Google News (free, no key).
US stocks: Finnhub company news (uses FINNHUB_API_KEY), with Google News as a backup.
"""

import os
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus

import requests
from dotenv import load_dotenv

load_dotenv()

DAYS_BACK = 182  # about 6 months
HEADERS = {"User-Agent": "Mozilla/5.0 (Jarvis portfolio tracker)"}

# Words at the end of company names that make news searches too narrow.
NAME_ENDINGS = re.compile(r"[\s,]+(limited|ltd\.?|inc\.?|incorporated|corporation|corp\.?|plc|co\.?)$", re.I)

TAGS = {
    "Results": ["result", "q1", "q2", "q3", "q4", "quarter", "profit", "revenue", "earnings", "ebitda"],
    "Deals": ["acquire", "acquisition", "stake", "deal", "merger", "order", "contract", "partnership", "buyout"],
    "Analysts": ["target price", "target", "rating", "upgrade", "downgrade", "brokerage", "analyst", "outperform"],
    "Dividends": ["dividend", "bonus", "split", "buyback", "record date"],
}
# Search-bait pages that aren't news: price "predictions" and auto-generated forecast pages.
NOT_NEWS = re.compile(
    r"price prediction|stock forecast|earnings date, reports and estimates|share price today live",
    re.I,
)


def clean_company_name(name: str) -> str:
    """'Reliance Industries Limited' -> 'Reliance Industries'."""
    name = name.strip()
    while True:
        shorter = NAME_ENDINGS.sub("", name).strip()
        if shorter == name:
            return name
        name = shorter


def tag_for(headline: str) -> str:
    """Put a headline in a simple group, using words it contains."""
    text = headline.lower()
    for tag, words in TAGS.items():
        if any(re.search(rf"\b{re.escape(word)}", text) for word in words):
            return tag
    return "Company news"


def _tidy(items: list[dict], limit: int) -> list[dict]:
    """Newest first, no repeated headlines."""
    seen, result = set(), []
    for item in sorted(items, key=lambda i: i["published"], reverse=True):
        if NOT_NEWS.search(item["title"]):
            continue
        key = re.sub(r"\W+", "", item["title"].lower())[:80]
        if key and key not in seen:
            seen.add(key)
            result.append(item)
    return result[:limit]


def parse_google_rss(xml_text: str, since: date) -> list[dict]:
    """Read Google News RSS into a list of {title, source, url, published, tag}."""
    items = []
    for item in ET.fromstring(xml_text).iter("item"):
        title = (item.findtext("title") or "").strip()
        source_tag = item.find("source")
        source = (source_tag.text or "").strip() if source_tag is not None else ""
        source = source or "Unknown source"
        # Google adds " - Source name" to the end of every title.
        if title.endswith(f" - {source}"):
            title = title[: -len(f" - {source}")].strip()
        try:
            published = parsedate_to_datetime(item.findtext("pubDate"))
        except (TypeError, ValueError):
            continue
        if published.date() < since or not title:
            continue
        items.append({
            "title": title,
            "source": source,
            "url": (item.findtext("link") or "").strip(),
            "published": published,
            "tag": tag_for(title),
        })
    return items


def google_news(company: str, limit: int = 60, extra: str = "") -> list[dict]:
    """Search Google News for the company over the last 6 months."""
    since = date.today() - timedelta(days=DAYS_BACK)
    query = f'"{clean_company_name(company)}"{extra} after:{since:%Y-%m-%d}'
    url = (
        "https://news.google.com/rss/search?q="
        f"{quote_plus(query)}&hl=en-IN&gl=IN&ceid=IN:en"
    )
    response = requests.get(url, headers=HEADERS, timeout=10)
    response.raise_for_status()
    return _tidy(parse_google_rss(response.text, since), limit)


def parse_finnhub(articles: list[dict]) -> list[dict]:
    """Read Finnhub's company-news answer into the same shape as Google's."""
    items = []
    for a in articles:
        title = (a.get("headline") or "").strip()
        if not title or not a.get("datetime"):
            continue
        items.append({
            "title": title,
            "source": (a.get("source") or "Unknown source").strip(),
            "url": a.get("url") or "",
            "published": datetime.fromtimestamp(a["datetime"], tz=timezone.utc),
            "tag": tag_for(title),
        })
    return items


def mentions_company(headline: str, words: list[str]) -> bool:
    """True if the headline names the company or its ticker (e.g. 'Apple' or 'AAPL')."""
    text = headline.lower()
    return any(re.search(rf"\b{re.escape(w.lower())}\b", text) for w in words if w)


def finnhub_news(symbol: str, company_name: str, limit: int = 60) -> list[dict]:
    """US company news from Finnhub over the last 6 months (needs FINNHUB_API_KEY).

    Finnhub also tags general market articles with the ticker, so we keep only
    headlines that actually name the company or its ticker.
    """
    key = os.getenv("FINNHUB_API_KEY")
    if not key:
        return []
    today = date.today()
    response = requests.get(
        "https://finnhub.io/api/v1/company-news",
        params={"symbol": symbol, "from": f"{today - timedelta(days=DAYS_BACK)}", "to": f"{today}"},
        headers={"X-Finnhub-Token": key},
        timeout=10,
    )
    response.raise_for_status()
    words = [symbol, clean_company_name(company_name)]
    items = [i for i in parse_finnhub(response.json()) if mentions_company(i["title"], words)]
    return _tidy(items, limit)


def company_news(symbol: str, company_name: str) -> list[dict]:
    """The best news we can get for one stock, newest first."""
    if symbol.endswith((".NS", ".BO")):
        return google_news(company_name)

    items = []
    try:
        items = finnhub_news(symbol, company_name)
    except requests.RequestException:
        pass
    if len(items) < 10:  # not much from Finnhub: add Google News too
        try:
            items += google_news(company_name, extra=" stock")
        except requests.RequestException:
            if not items:
                raise
    return _tidy(items, 60)

if __name__ == "__main__":
    import sys

    symbol = sys.argv[1] if len(sys.argv) > 1 else "RELIANCE.NS"
    name = sys.argv[2] if len(sys.argv) > 2 else "Reliance Industries Limited"
    for n in company_news(symbol, name)[:10]:
        print(f"{n['published']:%d %b %Y} | {n['source']:<25} | {n['tag']:<12} | {n['title']}")