from portfolio_tracker.formatting import group_indian, money, pct


def test_indian_grouping():
    assert group_indian(999) == "999"
    assert group_indian(1000) == "1,000"
    assert group_indian(194263) == "1,94,263"
    assert group_indian(3527709) == "35,27,709"


def test_money_rupees_negative():
    assert money(-194263.52, "₹") == "−₹1,94,263.52"


def test_money_dollars_and_plus():
    assert money(1234.5, "$") == "$1,234.50"
    assert money(540, "₹", 0, plus=True) == "+₹540"
    assert money(0, "₹", 0, plus=True) == "₹0"


def test_pct():
    assert pct(5.514) == "+5.51%"
    assert pct(-0.72) == "−0.72%"
    assert pct(0) == "0.00%"