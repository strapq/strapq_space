"""
Exact money arithmetic.

Money columns are NUMERIC in the database but are surfaced to Python as floats
(asdecimal=False) so the rest of the codebase and the JSON API keep working.
Anything that *changes* a balance or computes a fee must go through these
helpers: they do the arithmetic in Decimal and round half-up to kobo, then
hand back a float for assignment to model attributes.

    new_balance = add(user.wallet_balance, paid)        # float, 2dp exact
    fee = pct(order.delivery_fee, rate)                 # float, 2dp exact
    kobo = to_kobo(order.total_price)                   # int for Paystack
"""
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation

CENT = Decimal("0.01")


def D(x) -> Decimal:
    """Coerce a float/int/str/Decimal/None to Decimal without binary-float noise."""
    if x is None:
        return Decimal(0)
    if isinstance(x, Decimal):
        return x
    try:
        return Decimal(str(x))
    except (InvalidOperation, ValueError):
        return Decimal(0)


def money_d(x) -> Decimal:
    """Round to kobo (half-up) and return a Decimal."""
    return D(x).quantize(CENT, rounding=ROUND_HALF_UP)


def money(x) -> float:
    """Round to kobo (half-up) and return a float suitable for a model attribute."""
    return float(money_d(x))


def add(*xs) -> float:
    return money(sum((D(x) for x in xs), Decimal(0)))


def sub(a, b) -> float:
    return money(D(a) - D(b))


def pct(amount, rate) -> float:
    """amount × rate, rounded to kobo."""
    return money(D(amount) * D(rate))


def to_kobo(x) -> int:
    """Naira → integer kobo for Paystack."""
    return int(money_d(x) * 100)


def from_kobo(k) -> float:
    return money(D(int(k)) / 100)
