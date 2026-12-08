from dataclasses import asdict

from fastapi import FastAPI

from portfolio_tracker.db import load_trades
from portfolio_tracker.portfolio import build_holdings, value_holding

app = FastAPI(title="Portfolio Tracker API")


@app.get("/")
def home() -> dict:
    return {"message": "Portfolio Tracker API is running"}


@app.get("/trades")
def get_trades() -> list[dict]:
    return [asdict(trade) for trade in load_trades()]


@app.get("/portfolio")
def get_portfolio() -> list[dict]:
    holdings = build_holdings(load_trades())
    return [value_holding(h) for h in holdings.values()]