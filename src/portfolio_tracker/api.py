from dataclasses import asdict
from datetime import date
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from portfolio_tracker.db import add_trade, delete_trade, list_trades, load_trades
from portfolio_tracker.portfolio import Trade, build_holdings, value_holding

app = FastAPI(title="Portfolio Tracker API")


class TradeIn(BaseModel):
    """What a user must send to add a trade."""
    symbol: str = Field(min_length=1, examples=["RELIANCE.NS"])
    side: Literal["BUY", "SELL"]
    quantity: float = Field(gt=0, examples=[10])
    price: float = Field(gt=0, examples=[1250])
    trade_date: date


@app.get("/")
def home() -> dict:
    return {"message": "Portfolio Tracker API is running"}


@app.get("/trades")
def get_trades() -> list[dict]:
    return list_trades()


@app.post("/trades", status_code=201)
def create_trade(trade_in: TradeIn) -> dict:
    trade = Trade(
        trade_in.symbol.upper(),
        trade_in.side,
        trade_in.quantity,
        trade_in.price,
        trade_in.trade_date,
    )
    try:
        build_holdings(load_trades() + [trade])
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    trade_id = add_trade(trade)
    return {"id": trade_id, **asdict(trade)}


@app.delete("/trades/{trade_id}")
def remove_trade(trade_id: int) -> dict:
    rows = list_trades()
    if not any(row["id"] == trade_id for row in rows):
        raise HTTPException(status_code=404, detail=f"Trade {trade_id} not found")

    remaining = [
        Trade(r["symbol"], r["side"], r["quantity"], r["price"], r["trade_date"])
        for r in rows
        if r["id"] != trade_id
    ]
    try:
        build_holdings(remaining)
    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=f"Can't delete this trade: it would break later sales ({error})",
        )

    delete_trade(trade_id)
    return {"deleted": trade_id}


@app.get("/portfolio")
def get_portfolio() -> list[dict]:
    holdings = build_holdings(load_trades())
    return [value_holding(h) for h in holdings.values()]