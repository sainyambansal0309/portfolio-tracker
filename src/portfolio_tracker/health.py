"""Portfolio Health Score: 6 simple, explainable checks that add up to 100 points.

Each check gives full points at a "healthy" level, zero at a "risky" level,
and a straight line in between. Every rule is written out so users can see why.
"""

from dataclasses import dataclass


@dataclass
class Check:
    name: str
    points: float
    max_points: int
    finding: str   # what we saw in this portfolio
    tip: str       # what would raise the score


def scale(value: float, best: float, worst: float) -> float:
    """1.0 at `best`, 0.0 at `worst`, a straight line in between (works in either direction)."""
    if best == worst:
        return 1.0
    fraction = (value - worst) / (best - worst)
    return max(0.0, min(1.0, fraction))


def health_checks(
    stock_weights: dict[str, float],
    sector_weights: dict[str, float],
    market_weights: dict[str, float],
    gap_vs_index: float | None,
    weight_in_big_losers: float,
) -> list[Check]:
    """All weights are % of the whole portfolio (in rupees). gap_vs_index is in percentage points."""
    checks = []

    top_stock, top_weight = max(stock_weights.items(), key=lambda kv: kv[1])
    checks.append(Check(
        "Biggest single stock", 25 * scale(top_weight, best=15, worst=50), 25,
        f"{top_stock} is {top_weight:.0f}% of your portfolio.",
        "Keeping any one stock under about 15% means one bad result can't sink you."
        if top_weight > 15 else "No single stock dominates. Nice.",
    ))

    count = len(stock_weights)
    checks.append(Check(
        "Number of stocks", 15 * scale(count, best=10, worst=0), 15,
        f"You hold {count} stock{'s' if count != 1 else ''}.",
        "Around 10 or more different stocks spreads your risk." if count < 10 else "Well spread across stocks.",
    ))

    top_sector, sector_weight = max(sector_weights.items(), key=lambda kv: kv[1])
    checks.append(Check(
        "Sector spread", 20 * scale(sector_weight, best=30, worst=80), 20,
        f"{top_sector} is {sector_weight:.0f}% of your money.",
        "Try to keep any one sector under about 30%, so one industry's bad year hurts less."
        if sector_weight > 30 else "Your money is spread across industries.",
    ))

    smaller_market = min(market_weights.values()) if len(market_weights) > 1 else 0.0
    checks.append(Check(
        "India and US mix", 10 * scale(smaller_market, best=10, worst=0), 10,
        "You invest in only one country." if len(market_weights) < 2
        else f"Your smaller market is {smaller_market:.0f}% of the portfolio.",
        "Holding some of both markets protects you if one country's market has a bad stretch."
        if smaller_market < 10 else "You're spread across both markets.",
    ))

    if gap_vs_index is None:
        checks.append(Check("Against the index", 10, 20, "Not enough history yet to compare.",
                            "This check fills in after about a week of trading days."))
    else:
        side = "ahead of" if gap_vs_index >= 0 else "behind"
        checks.append(Check(
            "Against the index", 20 * scale(gap_vs_index, best=5, worst=-10), 20,
            f"You're {abs(gap_vs_index):.1f} points {side} the index since your first trade.",
            "Being behind the index for long is a sign an index fund might serve you better."
            if gap_vs_index < 0 else "You're beating the index.",
        ))

    checks.append(Check(
        "Keeping losses small", 10 * scale(weight_in_big_losers, best=0, worst=30), 10,
        f"{weight_in_big_losers:.0f}% of your money is in stocks down more than 20%.",
        "Re-check why you hold stocks that are down a lot, rather than waiting by habit."
        if weight_in_big_losers > 0 else "None of your stocks is down more than 20%.",
    ))
    return checks


def total_score(checks: list[Check]) -> int:
    return round(sum(c.points for c in checks))


def score_label(score: int) -> str:
    if score >= 80:
        return "Strong"
    if score >= 60:
        return "Fair"
    if score >= 40:
        return "Needs work"
    return "Risky"