"""Largest Remainder split of an amount into parts that always sum exactly to it."""

import math
from collections.abc import Sequence
from decimal import Decimal
from fractions import Fraction

CENT = Decimal("0.01")


def allocate(total: Decimal, weights: Sequence[Decimal], quantum: Decimal = CENT) -> list[Decimal]:
    """Split ``total`` proportionally to ``weights`` into multiples of ``quantum``.

    Every part gets the floor of its exact share; the units left over go one each to the parts
    with the largest remainders (a tie goes to the earlier part). Shares are exact fractions, so
    equal remainders really tie. ``total`` must be a non-negative multiple of ``quantum``; the
    weights must be non-negative with a positive sum.
    """
    units = Fraction(total) / Fraction(quantum)
    if total < 0 or units.denominator != 1:
        raise ValueError(f"total {total} is not a non-negative multiple of {quantum}")
    weight_sum = sum(map(Fraction, weights), Fraction(0))
    if weight_sum <= 0 or any(w < 0 for w in weights):
        raise ValueError("weights must be non-negative with a positive sum")
    exact = [units * Fraction(w) / weight_sum for w in weights]
    parts = [math.floor(share) for share in exact]
    left = int(units) - sum(parts)
    by_remainder = sorted(range(len(exact)), key=lambda i: (parts[i] - exact[i], i))
    for i in by_remainder[:left]:
        parts[i] += 1
    return [part * quantum for part in parts]
