from dataclasses import asdict
from datetime import date
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from portfolio_tracker.db import DEMO_EMAIL, list_trades, load_trades
from portfolio_tracker.portfolio import Trade, build_holdings, value_holding
from portfolio_tracker.services import TradeNotFoundError, record_trade, remove_trade

app = FastAPI(title="Jarvis Portfolio API")


class TradeIn(BaseModel):
    """What a user must send to add a trade."""
    symbol: str = Field(min_length=1, examples=["RELIANCE.NS"])
    side: Literal["BUY", "SELL"]
    quantity: float = Field(gt=0, examples=[10])
    price: float = Field(gt=0, examples=[1250])
    trade_date: date


@app.get("/")
def home() -> dict:
    return {"message": "Jarvis Portfolio API is running"}


@app.get("/trades")
def get_trades() -> list[dict]:
    return list_trades(DEMO_EMAIL)


@app.post("/trades", status_code=201)
def create_trade(trade_in: TradeIn) -> dict:
    trade = Trade(
        trade_in.symbol.strip().upper(),
        trade_in.side,
        trade_in.quantity,
        trade_in.price,
        trade_in.trade_date,
    )
    try:
        trade_id = record_trade(trade, DEMO_EMAIL)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    return {"id": trade_id, **asdict(trade)}


@app.delete("/trades/{trade_id}")
def delete_trade_endpoint(trade_id: int) -> dict:
    try:
        remove_trade(trade_id, DEMO_EMAIL)
    except TradeNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    return {"deleted": trade_id}


@app.get("/portfolio")
def get_portfolio() -> list[dict]:
    holdings = build_holdings(load_trades(DEMO_EMAIL))
    return [value_holding(h) for h in holdings.values()]