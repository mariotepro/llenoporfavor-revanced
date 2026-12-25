"""Tests of the numbers and the days in the server."""

import pytest

import figures


def test_the_day_is_that_of_spain():
    assert figures.today() == figures.datetime.now(figures.ZONE).date()


@pytest.mark.parametrize(
    ("text", "decimals", "number"),
    [
        ("74,74", 2, 7474),
        ("74.74", 2, 7474),
        ("74,7", 2, 7470),
        ("0", 2, 0),
        ("1.234,56", 2, 123456),
        ("1.234", 2, None),
        ("1,429", 3, 1429),
        ("1.429", 3, 1429),
        ("213.716", 0, 213716),
        ("213 716", 0, 213716),
        ("213716", 0, 213716),
        ("213.7", 0, None),
        ("1.23.456", 0, None),
        ("12,345", 2, None),
        ("-1", 2, None),
        ("1e5", 2, None),
        ("NaN", 2, None),
        ("٣", 0, None),
        ("1,234.56", 2, None),
        ("9" * 5000, 2, None),
        ("", 2, None),
    ],
)
def test_parse(text, decimals, number):
    assert figures.parse(text, decimals) == number


def test_show():
    assert figures.show(123456789, 2) == "1.234.567,89"
    assert figures.show(1429, 3) == "1,429"
    assert figures.show(213716) == "213.716"
