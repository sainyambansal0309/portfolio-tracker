import pytest

from portfolio_tracker.health import health_checks, scale, score_label, total_score


def test_scale_both_directions():
    assert scale(15, best=15, worst=50) == 1.0
    assert scale(50, best=15, worst=50) == 0.0
    assert scale(32.5, best=15, worst=50) == pytest.approx(0.5)
    assert scale(5, best=10, worst=0) == pytest.approx(0.5)
    assert scale(99, best=10, worst=0) == 1.0


def test_concentrated_portfolio_scores_low():
    checks = health_checks(
        stock_weights={"RELIANCE": 100.0},
        sector_weights={"Energy": 100.0},
        market_weights={"India": 100.0},
        gap_vs_index=-12.0,
        weight_in_big_losers=100.0,
    )
    assert total_score(checks) == 2           # only 1.5 points for holding one stock
    assert score_label(total_score(checks)) == "Risky"


def test_well_spread_portfolio_scores_full():
    stocks = {f"S{i}": 10.0 for i in range(10)}
    checks = health_checks(
        stock_weights=stocks,
        sector_weights={"Tech": 30.0, "Banks": 30.0, "Energy": 20.0, "FMCG": 20.0},
        market_weights={"India": 70.0, "US": 30.0},
        gap_vs_index=6.0,
        weight_in_big_losers=0.0,
    )
    assert total_score(checks) == 100
    assert score_label(100) == "Strong"
    assert sum(c.max_points for c in checks) == 100


def test_no_history_gives_half_points_for_index_check():
    checks = health_checks({"A": 50.0, "B": 50.0}, {"Tech": 100.0}, {"US": 100.0}, None, 0.0)
    index_check = [c for c in checks if c.name == "Against the index"][0]
    assert index_check.points == 10