"""Turn numbers into money and percentages the way Indian and US apps show them."""


def group_indian(number: int) -> str:
    """1946352 -> '19,46,352' (last three digits, then groups of two)."""
    digits = str(abs(number))
    if len(digits) <= 3:
        return digits
    head, last_three = digits[:-3], digits[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join(groups + [last_three])


def money(value: float, sign: str, decimals: int = 2, plus: bool = False) -> str:
    """Money with the minus before the currency sign.

    money(-194263.52, "₹") -> '−₹1,94,263.52'   (Indian grouping for rupees)
    money(1234.5, "$")      -> '$1,234.50'
    money(540, "₹", 0, plus=True) -> '+₹540'
    """
    rounded = round(abs(value), decimals)
    whole = int(rounded)
    fraction = f"{rounded - whole:.{decimals}f}"[1:] if decimals else ""
    grouped = group_indian(whole) if sign == "₹" else f"{whole:,}"
    if value < 0 and rounded != 0:
        prefix = "−"
    elif plus and rounded != 0:
        prefix = "+"
    else:
        prefix = ""
    return f"{prefix}{sign}{grouped}{fraction}"


def pct(value: float, decimals: int = 2) -> str:
    """5.514 -> '+5.51%', -0.72 -> '−0.72%'."""
    rounded = round(value, decimals)
    if rounded > 0:
        return f"+{rounded:.{decimals}f}%"
    if rounded < 0:
        return f"−{abs(rounded):.{decimals}f}%"
    return f"{0:.{decimals}f}%"