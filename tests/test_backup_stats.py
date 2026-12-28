import pandas as pd
import pytest

from portfolio_tracker.fundamentals import backup_stats, ratios_from_statements

DATES = pd.to_datetime(["2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"])
INCOME = pd.DataFrame(
    [[900, 1000, 1000, 1000, 1000], [50, 100, 100, 100, 100]],
    index=["Total Revenue", "Net Income"], columns=DATES, dtype=float,
)
# Indian companies publish a balance sheet every half year, so the newest column can be empty.
BALANCE = pd.DataFrame(
    [[2000, None], [500, None]],
    index=["Stockholders Equity", "Total Debt"],
    columns=pd.to_datetime(["2026-03-31", "2026-06-30"]), dtype=float,
)


def test_ratios_worked_out_by_hand():
    r = ratios_from_statements(80, 100, INCOME, BALANCE, dividends_last_year=2)
    assert r["marketCap"] == 8000
    assert r["trailingEps"] == pytest.approx(4)       # 400 profit / 100 shares
    assert r["trailingPE"] == pytest.approx(20)       # 80 / 4
    assert r["priceToBook"] == pytest.approx(4)       # 8000 / 2000
    assert r["returnOnEquity"] == pytest.approx(0.2)  # 400 / 2000
    assert r["debtToEquity"] == pytest.approx(25)     # 500 / 2000, as a percentage
    assert r["trailingAnnualDividendYield"] == pytest.approx(0.025)


def test_missing_quarter_or_loss_gives_no_pe():
    gap = INCOME.copy()
    gap.loc["Net Income", DATES[2]] = None
    assert "trailingPE" not in ratios_from_statements(80, 100, gap, BALANCE)
    loss = INCOME.copy()
    loss.loc["Net Income"] = -10.0
    r = ratios_from_statements(80, 100, loss, BALANCE)
    assert "trailingPE" not in r and r["trailingEps"] == pytest.approx(-0.4)


def test_statements_in_another_currency_are_not_mixed_with_the_price():
    r = ratios_from_statements(80 * 90, 100, INCOME, BALANCE)
    assert "trailingPE" not in r and "priceToBook" not in r and "trailingEps" not in r
    assert r["returnOnEquity"] == pytest.approx(0.2)


def test_one_failed_request_does_not_lose_the_rest():
    class Ticker:
        fast_info = {"lastPrice": 80, "shares": 100, "yearLow": 60, "yearHigh": 95}
        quarterly_income_stmt = INCOME
        dividends = pd.Series([1.0, 9.0], index=pd.to_datetime(
            [pd.Timestamp.now() - pd.Timedelta(days=30), pd.Timestamp.now() - pd.Timedelta(days=800)]))

        @property
        def quarterly_balance_sheet(self):
            raise RuntimeError("rate limited")

    r = backup_stats(Ticker())
    assert r["trailingPE"] == pytest.approx(20)
    assert r["fiftyTwoWeekHigh"] == 95
    assert r["trailingAnnualDividendYield"] == pytest.approx(1 / 80)
    assert "priceToBook" not in r