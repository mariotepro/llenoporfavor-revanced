"""Tests of the numbers, the days and what is worked out from them."""

from datetime import date

import pytest

import figures


@pytest.fixture(autouse=True)
def today(monkeypatch):
    """Always the same day."""
    monkeypatch.setattr(figures, "today", lambda: date(2027, 1, 15))


def expense(day="2027-01-10", cents=1000, **values):
    return {"day": day, "cents": cents, "kind": "repostaje", "km": None, "hundredths": None, "is_full": True, **values}


def test_the_day_is_that_of_spain(monkeypatch):
    monkeypatch.undo()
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
    assert figures.euros(123456789) == "1.234.567,89\N{NO-BREAK SPACE}€"
    assert figures.show(1429, 3) == "1,429"
    assert figures.show(213716) == "213.716"
    assert figures.show_day("2027-01-02") == "2 ene"
    assert figures.show_day("2026-09-30") == "30 sept 2026"
    assert figures.show_month("2026-12") == "Diciembre 2026"


@pytest.mark.parametrize(
    ("month", "back", "previous"), [("2027-01", 1, "2026-12"), ("2027-01", 0, "2027-01"), ("2027-01", 13, "2025-12")]
)
def test_previous_month(month, back, previous):
    assert figures.previous_month(month, back) == previous


def test_chart():
    drawn = figures.chart([expense(cents=8001), expense("2026-12-31", 100), expense("2026-07-31", 999999)])
    assert [column["name"] for column in drawn["columns"]] == ["ago", "sept", "oct", "nov", "dic", "ene"]
    assert [column["dots"] for column in drawn["columns"]] == [0, 0, 0, 0, 1, 4]
    assert [column["euros"] for column in drawn["columns"]][-2:] == ["1", "80"]
    assert drawn["dot"] == "20"


def test_an_empty_chart():
    assert all(column["dots"] == 0 for column in figures.chart([])["columns"])


@pytest.mark.parametrize(
    ("before", "now", "words"),
    [
        (5000, 8000, "30\N{NO-BREAK SPACE}€ más"),
        (8000, 5000, "30\N{NO-BREAK SPACE}€ menos"),
        (8000, 8010, "Lo mismo"),
        (110000, 10000, "1.000\N{NO-BREAK SPACE}€ menos"),
    ],
)
def test_versus_last_month(before, now, words):
    expenses = [expense(cents=now), expense("2026-12-15", before), expense("2026-12-16", 999)]
    assert figures.versus_last_month(expenses) == (words, "diciembre")


def test_nothing_to_compare_with():
    assert figures.versus_last_month([expense(), expense("2026-12-16")]) is None


def fill(km, hundredths, is_full=True, **values):
    return expense(km=km, hundredths=hundredths, is_full=is_full, **values)


@pytest.mark.parametrize(
    ("fills", "trips"),
    [
        ([], []),
        ([fill(1000, 5000)], []),
        ([fill(2000, 6000), fill(1000, 5000)], [(6000, 1000)]),
        ([fill(1000, 5000), fill(1500, 2000, False), fill(2000, 4000)], [(6000, 1000)]),
        ([fill(900, 700, False), fill(1000, 5000), fill(2000, 4000)], [(4000, 1000)]),
        ([fill(1000, 5000), fill(1000, 4000)], []),
        ([fill(1000, 5000), fill(2000, None)], []),
        ([fill(1000, 5000), fill(None, 4000), fill(2000, 4000, kind="recarga")], []),
    ],
)
def test_consumption(fills, trips):
    assert figures.consumption(fills) == trips


def test_liters_for_each_100_km():
    assert figures.per_100_km([(5230, 934)]) == "5,6"
    assert figures.per_100_km([(6000, 1000), (4000, 1000)]) == "5,0"
    assert figures.per_100_km([]) is None
