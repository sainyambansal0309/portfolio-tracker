-- Database schema for the portfolio tracker.
-- Safe to run more than once: it only creates what doesn't exist yet.

CREATE TABLE IF NOT EXISTS trades (
    id          INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    symbol      TEXT NOT NULL,
    side        TEXT NOT NULL CHECK (side IN ('BUY', 'SELL')),
    quantity    NUMERIC(18, 4) NOT NULL CHECK (quantity > 0),
    price       NUMERIC(18, 4) NOT NULL CHECK (price > 0),
    trade_date  DATE NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);