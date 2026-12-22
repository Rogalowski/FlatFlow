from decimal import Decimal as D

import pytest

from apps.core.allocation import allocate


def test_parts_sum_exactly_to_the_total() -> None:
    parts = allocate(D("100.00"), [D(1), D(1), D(1)])
    assert parts == [D("33.34"), D("33.33"), D("33.33")]
    assert sum(parts) == D("100.00")


def test_the_largest_remainder_gets_the_spare_cent() -> None:
    # exact shares 4.418 / 2.971 / 2.611: the floors leave one cent, the first has the largest rest
    parts = allocate(D("10.00"), [D("0.4418"), D("0.2971"), D("0.2611")])
    assert parts == [D("4.42"), D("2.97"), D("2.61")]


def test_spec3_weights_of_occupied_rooms_normalize_to_one() -> None:
    # Spec test 3: rooms 44.18 % and 26.11 % occupied -> 62.85 % / 37.15 %
    assert allocate(D("1.0000"), [D("0.4418"), D("0.2611")], D("0.0001")) == [
        D("0.6285"),
        D("0.3715"),
    ]


def test_a_zero_weight_gets_nothing() -> None:
    # Shape of spec test 4: the Internet opt-out pays 0.00, the other two 30.00 each
    assert allocate(D("60.00"), [D(1), D(0), D(1)]) == [D("30.00"), D("0.00"), D("30.00")]


def test_zero_total() -> None:
    assert allocate(D("0.00"), [D(1), D(2)]) == [D("0.00"), D("0.00")]


def test_equal_remainders_tie_to_the_earlier_part() -> None:
    # 6.67 / 46.67 / 46.67 grosze: all remainders are exactly 2/3, so the first two get a grosz
    assert allocate(D("1.00"), [D(1), D(7), D(7)]) == [D("0.07"), D("0.47"), D("0.46")]


@pytest.mark.parametrize(
    ("total", "weights"),
    [
        (D("-1.00"), [D(1)]),
        (D("0.005"), [D(1)]),
        (D("1.00"), [D(0), D(0)]),
        (D("1.00"), [D(2), D(-1)]),
        (D("1.00"), []),
    ],
)
def test_rejects_invalid_input(total: D, weights: list[D]) -> None:
    with pytest.raises(ValueError):
        allocate(total, weights)
