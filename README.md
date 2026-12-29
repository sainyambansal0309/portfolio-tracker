# Jarvis: your Indian and US stocks in one place

**Live app → [jarvis-sainyam.streamlit.app](https://jarvis-sainyam.streamlit.app)** · try it with no sign-up through **Look around the demo**

I invest in both Indian and US stocks, and no app showed them properly side by side.
So I built Jarvis: a portfolio tracker with live prices, honest profit and loss,
a day-by-day comparison against the NIFTY 50 and the S&P 500, company news with
sources, quarterly results, and a health score that explains itself.

![Jarvis dashboard](docs/screenshots/dashboard.png)

---

## What it does

| | |
|---|---|
| **Two markets, kept apart** | Indian holdings in ₹, US holdings in $, plus one combined total in ₹ at today's exchange rate. Indian amounts use lakh/crore grouping (₹1,94,263). |
| **Live dashboard** | Portfolio value, today's P&L, unrealised P&L, how far ahead of or behind the index you are, holdings with weight bars, sectors, today's movers and a short written summary. |
| **You vs the market** | Time-weighted daily returns compared with the NIFTY 50 or S&P 500 over the same days, plus XIRR (yearly return) once your investments are 3 months old. |
| **Buy / Sell** | Search any NSE, BSE, NASDAQ or NYSE stock by name. The live price fills in automatically; you choose buy or sell and a quantity. Overselling is blocked. |
| **Stock pages** | Candlestick or line chart with volume, your average buy price, your position, 6 months of company news (each story with its source and a link), key ratios, and the last few quarters' results. |
| **Daily Brief** | Index levels, a plain-English summary of your day in each market, upcoming results dates for your companies, and fresh news on your biggest holdings. |
| **Health Score** | A score out of 100 from 6 explainable checks: concentration, number of stocks, sector spread, India/US mix, performance against the index and keeping losses small. |
| **Private by default** | Google sign-in. Each user sees only their own trades. A read-only demo portfolio lets anyone look around first. |

| Stock page | Fundamentals | Health Score |
|---|---|---|
| ![Stock page with news](docs/screenshots/stock-news.png) | ![Fundamentals and results](docs/screenshots/fundamentals.png) | ![Health score](docs/screenshots/health.png) |

| Landing page | Buy / Sell | Daily Brief |
|---|---|---|
| ![Landing page](docs/screenshots/landing.png) | ![Buy and sell page](docs/screenshots/trade.png) | ![Daily brief](docs/screenshots/brief.png) |

---

## How the numbers work

- **Average cost.** Each buy updates a weighted average price; sells don't change it. Selling everything resets it.
- **Realised vs unrealised P&L.** Realised = (sell price − average cost) × shares sold. Unrealised = (live price − average cost) × shares still held. The dashboard shows unrealised only, so the % is always against money that is still invested.
- **Today's P&L.** (live price − previous close) × shares, per holding.
- **You vs the market (time-weighted return).** For each trading day: yesterday's holdings valued at today's prices ÷ the same holdings at yesterday's prices − 1. Chaining those days removes the effect of adding or withdrawing money, so you're compared with the index fairly.
- **XIRR.** The yearly rate that makes the present value of all buys, sells and today's value equal zero, solved by bisection. It's only shown after 90 days, because a yearly rate over a few weeks is misleading.
- **Health Score.** Each check gives full points at a healthy level and zero at a risky one, with a straight line in between. For example, the biggest single stock earns 25 points at ≤15% of the portfolio and 0 at ≥50%. The rules are in [`health.py`](src/portfolio_tracker/health.py).

---

## Tech stack

| Layer | Tools |
|---|---|
| App | Python 3.11, Streamlit (UI, Google sign-in), Plotly (charts) |
| API | FastAPI with Pydantic validation (`/trades`, `/portfolio`) |
| Database | PostgreSQL (Neon in the cloud), psycopg 3, parameterised SQL |
| Market data | Finnhub (US prices and news), yfinance (Indian prices, history, fundamentals, results dates), Google News RSS (Indian news) |
| Quality | pytest (42 tests), uv for packages and the lock file |
| Hosting | Streamlit Community Cloud; Google Cloud OAuth for sign-in |

```mermaid
flowchart LR
    U[Browser] --> S[Streamlit app<br/>dashboard.py]
    S --> SV[services.py<br/>validation rules]
    SV --> DB[(PostgreSQL<br/>Neon)]
    S --> P[portfolio.py<br/>holdings & P&L]
    S --> A[analytics.py<br/>returns & XIRR]
    S --> H[health.py<br/>health score]
    S --> N[news.py]
    S --> F[fundamentals.py]
    P --> M[market_data.py]
    M --> FH[Finnhub]
    M --> YF[yfinance]
    N --> FH
    N --> GN[Google News RSS]
    F --> YF
    API[FastAPI api.py] --> SV
```

---

## Project structure

```
src/portfolio_tracker/
├── dashboard.py      # the Streamlit app: every page
├── styles.py         # fonts, colours, card styles, tab icon
├── formatting.py     # ₹ and $ formatting (Indian lakh/crore grouping)
├── portfolio.py      # trades → holdings, average cost, P&L
├── analytics.py      # time-weighted returns vs an index, XIRR
├── health.py         # the 6 health checks and the score
├── news.py           # company news with sources (Finnhub + Google News)
├── fundamentals.py   # key ratios and quarterly results
├── market_data.py    # live prices and stock search
├── services.py       # trade rules (no overselling, read-only demo)
├── db.py             # PostgreSQL access
├── api.py            # FastAPI endpoints
└── seed_demo.py      # fills the demo portfolio with real historical prices
tests/                # 42 pytest tests
schema.sql            # database tables
```

---

## Run it yourself

You need [uv](https://docs.astral.sh/uv/) and a PostgreSQL database.

```bash
git clone https://github.com/sainyambansal0309/portfolio-tracker.git
cd portfolio-tracker
uv sync
```

Create a `.env` file (it's git-ignored):

```
DATABASE_URL=postgresql://user:password@host:5432/dbname
FINNHUB_API_KEY=your_finnhub_key
```

For Google sign-in, add `.streamlit/secrets.toml` with an `[auth]` section (`redirect_uri`, `cookie_secret`, `client_id`, `client_secret`, `server_metadata_url`). See [Streamlit's authentication docs](https://docs.streamlit.io/develop/concepts/connections/authentication).

```bash
uv run streamlit run src/portfolio_tracker/dashboard.py   # the app
uv run python -m pytest                                    # the tests
uv run uvicorn portfolio_tracker.api:app --reload          # the API (docs at /docs)
```

---

## Honest limitations

- Prices can be delayed by a few minutes, and Indian prices come from an unofficial source (yfinance).
- Market open/closed doesn't account for exchange holidays yet.
- Today's P&L treats a stock bought today as if it was held since yesterday's close.
- US holdings are converted to ₹ at today's rate, not the rate on the day you bought.
- Yahoo usually has only the last 4–5 quarters of results. Companies that report in another currency (Infosys reports in US dollars) are converted at today's rate.
- Stock splits and bonus shares after you buy aren't adjusted for yet.
- The index comparison includes dividends for your stocks but not for the index, which slightly favours your portfolio.

## What's next

- A stock history page with realised P&L per trade, and editing a trade
- Importing past trades from a Groww or Zerodha CSV
- Price alerts
- Holiday calendars for NSE and US markets

---

Built by **Sainyam Bansal**, BTech CSE at VIT. For tracking only, not investment advice.
