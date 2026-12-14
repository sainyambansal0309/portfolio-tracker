-- Database schema for Jarvis.
-- Safe to run more than once: it only creates or changes what's missing.

CREATE TABLE IF NOT EXISTS trades (
    id          INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_email  TEXT NOT NULL,
    symbol      TEXT NOT NULL,
    side        TEXT NOT NULL CHECK (side IN ('BUY', 'SELL')),
    quantity    NUMERIC(18, 4) NOT NULL CHECK (quantity > 0),
    price       NUMERIC(18, 4) NOT NULL CHECK (price > 0),
    trade_date  DATE NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Upgrade databases created before login existed:
-- existing trades are given to the demo account.
ALTER TABLE trades ADD COLUMN IF NOT EXISTS user_email TEXT NOT NULL DEFAULT 'demo@jarvis.app';
ALTER TABLE trades ALTER COLUMN user_email DROP DEFAULT;

-- Makes "find this user's trades" fast, even with many users.
CREATE INDEX IF NOT EXISTS trades_user_email_idx ON trades (user_email);