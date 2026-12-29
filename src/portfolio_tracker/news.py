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
NAME_ENDINGS = re.compile(r"((,?\s+(&|and))?[\s,]+(company|co\.?)|[\s,]+(limited|ltd\.?|inc\.?|incorporated|corporation|corp\.?|plc|\(the\)))$", re.I)

# First words shared by many companies, so on their own they don't name one.
GROUP_NAMES = {"tata", "bajaj", "adani", "aditya", "mahindra", "indian", "india", "bharat", "hindustan",
               "state", "bank", "union", "central", "power", "general", "national", "united", "american",
               "first", "jindal", "godrej", "birla", "canara", "punjab", "oil", "steel", "life", "icici", "hdfc",
               "asian", "apollo", "international", "advanced", "applied", "texas", "western", "eastern",
               "northern", "southern", "global", "federal", "city", "coal", "shriram", "torrent", "piramal",
               "delta", "home", "standard", "royal", "great", "north", "south", "star", "super",
               "taiwan", "china", "japan", "korea", "walt", "wells"}

# What people really call a company, when it isn't part of its registered name.
ALSO_KNOWN_AS = {"LICI": "LIC", "GOOGL": "Google", "GOOG": "Google", "DIS": "Disney", "GROWW": "Groww",
                 "ETERNAL": "Zomato", "PAYTM": "Paytm", "NYKAA": "Nykaa", "INDIGO": "IndiGo"}

TAGS = {
    "Results": ["result", "q1", "q2", "q3", "q4", "quarter", "profit", "revenue", "earnings", "ebitda"],
    "Deals": ["acquire", "acquisition", "stake", "deal", "merger", "order", "contract", "partnership", "buyout"],
    "Analysts": ["target price", "target", "rating", "upgrade", "downgrade", "brokerage", "analyst", "outperform"],
    "Dividends": ["dividend", "bonus", "split", "buyback", "record date"],
}
# Search-bait pages that aren't news: price "predictions" and auto-generated forecast pages.
NOT_NEWS = re.compile(
    r"price prediction|stock forecast|earnings date, reports and estimates|share price today live"
    r"|share price, fundamentals|fundamentals & ratios|market cap [–-]|stock price, news|quote & history"
    r"|(stock|share) price\W*$|^gallery of|contracts at rs|outlook for the week"
    r"|live chart|option chain|seasonal returns|share price today - |stock price live|price target 20\d\d to",
    re.I,
)


def clean_company_name(name: str) -> str:
    """'Reliance Industries Limited' -> 'Reliance Industries'."""
    name = re.sub(r"^the\s+", "", name.strip(), flags=re.I)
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
        # Sometimes twice, spelled a little differently ("CNBC TV18" and "CNBCTV18").
        while " - " in title:
            start, end = title.rsplit(" - ", 1)
            if re.sub(r"\W", "", end.lower()) != re.sub(r"\W", "", source.lower()):
                break
            title = start.strip()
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


def windows() -> list[tuple[date, date]]:
    """The last 6 months cut into 3 parts, newest first, so big companies'
    newest stories don't crowd out everything older."""
    today, step = date.today(), DAYS_BACK // 3
    return [(today - timedelta(days=step * (i + 1)), today - timedelta(days=step * i)) for i in range(3)]


def search_name(company_name: str) -> str:
    """The name to search for: long official names are cut to how papers write them.

    'Adani Ports and Special Economic Zone Limited' -> 'Adani Ports'
    """
    name = clean_company_name(company_name)
    parts = name.split()
    small = {"&", "and", "of"}
    if len(parts) >= 4 and not small & {parts[0].lower(), parts[1].lower()} \
            and {parts[2].lower()} & {"and", "&"} and len(parts) > 4:
        return " ".join(parts[:2])
    return name


def headline_words(symbol: str, company_name: str) -> list[str]:
    """What a headline may call the company: ticker, full name, short name or initials."""
    ticker = re.sub(r"\.(NS|BO)$", "", symbol)
    name = clean_company_name(company_name)
    parts = name.split()
    if len(parts) > 1 and parts[0].lower() in GROUP_NAMES and parts[1].lower() == "and":
        # 'Oil and Natural Gas' is a topic, 'Oil and Natural Gas Corporation' is a company.
        name = re.sub(r"\s+(limited|ltd\.?)$", "", company_name.strip(), flags=re.I)
        words = [ticker, name]
    else:
        words = [ticker, name, search_name(company_name)]
    if ticker in ALSO_KNOWN_AS:
        words.append(ALSO_KNOWN_AS[ticker])
    # Other Reliance companies aren't Reliance Industries.
    other_reliance = parts[:1] == ["Reliance"] and name != "Reliance Industries"
    if len(parts) > 1 and len(parts[0]) >= 4 and parts[0].lower() not in GROUP_NAMES and not other_reliance:
        words.append(parts[0])                              # Reliance, Infosys
    letters = [p[0] for p in company_name.split() if p[0].isupper() or p == "&"]
    if symbol != ticker and len(letters) >= 3 and letters[-1] != "&":
        words.append("".join(letters))                      # Hindustan Unilever Limited -> HUL
    letters = [p[0] for p in parts if p[0].isupper() or p == "&"]
    if len(letters) >= 3 and letters[-1] != "&":
        words.append("".join(letters))                      # State Bank of India -> SBI, L&T, M&M
    return words


def google_news(symbol: str, company: str, limit: int = 60, extra: str = "") -> list[dict]:
    """Search Google News for the company, one part of the 6 months at a time."""
    words = headline_words(symbol, company)
    name = search_name(company)
    ticker = re.sub(r"\.(NS|BO)$", "", symbol)
    search = f'"{name}"'
    if ticker in ALSO_KNOWN_AS:
        search = f'("{name}" OR "{ALSO_KNOWN_AS[ticker]}")'
    if " " not in name and not extra:  # one-word names (MRF, Eternal) also mean other things
        extra = " (share OR shares OR stock OR profit OR results)"
    items, error = [], None
    for start, end in windows():
        query = (f'{search}{extra} '
                 f"after:{start:%Y-%m-%d} before:{end + timedelta(days=1):%Y-%m-%d}")
        url = f"https://news.google.com/rss/search?q={quote_plus(query)}&hl=en-IN&gl=IN&ceid=IN:en"
        try:
            response = requests.get(url, headers=HEADERS, timeout=10)
            response.raise_for_status()
            found = parse_google_rss(response.text, start)
        except (requests.RequestException, ET.ParseError) as problem:
            error = problem
            continue
        items += _tidy([i for i in found if mentions_company(i["title"], words)], limit // 3)
    if error and not items:
        raise error
    return _tidy(items, limit)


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
    """True if the headline names the company or its ticker (e.g. 'Apple' or 'AAPL').

    Tickers must be in capitals, because ALL, NOW or IDEA are also normal words, and
    one-letter tickers must be in brackets, like 'Ford (F)'.
    """
    for word in words:
        if len(word) == 1:
            if f"({word})" in headline:
                return True
        elif word and re.search(rf"(?<!\w){re.escape(word)}(?!\w)", headline,
                                0 if word.isupper() else re.I):
            return True
    return False


def finnhub_news(symbol: str, company_name: str, limit: int = 60) -> list[dict]:
    """US company news from Finnhub over the last 6 months (needs FINNHUB_API_KEY).

    Finnhub also tags general market articles with the ticker, so we keep only
    headlines that actually name the company or its ticker.
    """
    key = os.getenv("FINNHUB_API_KEY")
    if not key:
        return []
    words = [symbol, clean_company_name(company_name)]
    items = []
    for start, end in windows():
        response = requests.get(
            "https://finnhub.io/api/v1/company-news",
            params={"symbol": symbol, "from": f"{start}", "to": f"{end}"},
            headers={"X-Finnhub-Token": key},
            timeout=10,
        )
        response.raise_for_status()
        found = [i for i in parse_finnhub(response.json()) if mentions_company(i["title"], words)]
        items += _tidy(found, limit // 3)
    return _tidy(items, limit)


def company_news(symbol: str, company_name: str) -> list[dict]:
    """The best news we can get for one stock, newest first."""
    if symbol.endswith((".NS", ".BO")):
        return google_news(symbol, company_name)

    items = []
    try:
        items = finnhub_news(symbol, company_name)
    except requests.RequestException:
        pass
    if len(items) < 10:  # not much from Finnhub: add Google News too
        try:
            items += google_news(symbol, company_name, extra=" stock")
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
