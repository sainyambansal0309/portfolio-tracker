from datetime import date

import pytest

from portfolio_tracker.analytics import xirr


def test_xirr_simple_one_year_gain():
    cashflows = [(date(2025, 1, 1), -1000), (date(2026, 1, 1), 1100)]
    assert xirr(cashflows) == pytest.approx(0.10, abs=0.001)


def test_xirr_loss():
    cashflows = [(date(2025, 1, 1), -1000), (date(2026, 1, 1), 900)]
    assert xirr(cashflows) == pytest.approx(-0.10, abs=0.001)


def test_xirr_needs_money_in_and_out():
    assert xirr([(date(2025, 1, 1), -1000)]) is None