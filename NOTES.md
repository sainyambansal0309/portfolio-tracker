## Session notes: data layer

- US stocks get prices from Finnhub (official API). If Finnhub fails,
  the app automatically falls back to yfinance.
- Indian stocks (ending in .NS or .BO) use yfinance, because Finnhub's
  free plan doesn't cover India (403 error).
- prices.py fetches today's 1-minute candles and takes the latest price;
  if there's no data today (weekend/holiday), it uses the last 5 days.
- A wrong symbol fails with a clear error message instead of crashing.
- Run code with `uv run python -m portfolio_tracker.<file>`, not the
  Run button, so it uses the project's .venv and package imports work.
- git add / commit / push = save a snapshot and upload it to GitHub.