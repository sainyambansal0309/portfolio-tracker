from portfolio_tracker import finnhub_client, prices


def is_indian(symbol: str) -> bool:
    """Indian stocks end in .NS (NSE) or .BO (BSE)."""
    return symbol.upper().endswith((".NS", ".BO"))


def get_price(symbol: str) -> dict:
    """Get the latest price from the best source for this stock."""
    if is_indian(symbol):
        price, when = prices.get_latest_price(symbol)
        source = "yfinance"
    else:
        try:
            price, when = finnhub_client.get_quote(symbol)
            source = "finnhub"
        except Exception as error:
            print(f"  Finnhub failed for {symbol} ({error}), using yfinance")
            price, when = prices.get_latest_price(symbol)
            source = "yfinance (fallback)"

    return {"symbol": symbol, "price": price, "as_of": when, "source": source}


if __name__ == "__main__":
    for symbol in ["AAPL", "MSFT", "RELIANCE.NS", "TCS.NS", "WRONG123"]:
        try:
            quote = get_price(symbol)
            print(f"{quote['symbol']}: {quote['price']:.2f}  "
                  f"(as of {quote['as_of']}, from {quote['source']})")
        except Exception as error:
            print(f"{symbol}: failed -> {error}")