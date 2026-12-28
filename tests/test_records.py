"""Tests of the vehicles and the expenses that the phones send."""

import pytest
from conftest import CAR, TOLL, ago

import records
from icons import ART, COLORS, VEHICLES, symbol

pytestmark = pytest.mark.usefixtures("today")
FULL = {
    **TOLL,
    "kind": "repostaje",
    "km": 213716,
    "hundredths": 5230,
    "price": 1429,
    "is_full": True,
    "place": "Estación",
    "note": "Nota",
}


def test_a_whole_vehicle_and_a_whole_expense_stay_the_same():
    assert records.vehicle(CAR) == CAR
    assert records.expense(FULL) == FULL


def test_what_the_app_does_not_know_is_left_out():
    assert records.vehicle({**CAR, "user_id": 2}) == CAR
    assert records.expense({**TOLL, "id": 2}) == TOLL


@pytest.mark.parametrize(
    "wrong",
    [
        {"name": ""},
        {"name": "x" * 31},
        {"name": None},
        {"icon": "nave"},
        {"icon": ["berlina"]},
        {"color": ""},
        {"fuel": "Agua"},
        {"km": "1000"},
        {"km": True},
        {"km": 1.5},
        {"km": -1},
        {"km": 10_000_000},
        {"bought_on": "ayer"},
        {"insurance_due": "mañana"},
        {"insurance_due": 20270101},
        {"insurance_due": "20270101"},
        {"inspection_due": "2100-01-01"},
        {"inspection_due": "1949-12-31"},
        {"parts": "Aceite"},
        {"parts": ["Aceite"]},
        {"parts": [["Aceite"]]},
        {"parts": [["Aceite", 5]]},
        {"parts": [["x", "y"]] * 41},
        {"notes": "x" * 2001},
    ],
)
def test_a_wrong_vehicle(wrong):
    with pytest.raises(records.Wrong):
        records.vehicle({**CAR, **wrong})


@pytest.mark.parametrize(
    "wrong",
    [
        {"kind": "nave"},
        {"day": None},
        {"day": ago(-2)},
        {"cents": None},
        {"cents": 0},
        {"cents": 100_000_001},
        {"cents": "640"},
        {"vehicle": None},
        {"place": "x" * 81},
        {"note": 5},
        {"photos": "one"},
        {"photos": [1]},
        {"photos": ["x" * 41]},
        {"photos": ["one"] * 6},
        {"kind": "repostaje", "hundredths": "x"},
        {"kind": "repostaje", "price": 100_001},
        {"kind": "mantenimiento", "work": None},
    ],
)
def test_a_wrong_expense(wrong):
    with pytest.raises(records.Wrong):
        records.expense({**TOLL, **wrong})


def test_the_limits_are_allowed():
    assert records.vehicle(
        {**CAR, "name": "x" * 30, "km": 9_999_999, "parts": [["x" * 80, ""]] * 40}
    )
    assert records.expense(
        {**TOLL, "cents": 100_000_000, "day": ago(-1), "note": "x" * 2000}
    )
    assert records.expense(
        {**TOLL, "kind": "neumaticos", "cents": 0, "work": "Cambio de ruedas"}
    )


def test_the_fields_of_other_kinds_are_emptied():
    saved = records.expense({**FULL, "kind": "peaje", "work": "Aceite"})
    assert (saved["hundredths"], saved["price"], saved["is_full"], saved["work"]) == (
        None,
        None,
        False,
        "",
    )


def test_another_expense_keeps_what_it_was():
    assert (
        records.expense({**TOLL, "kind": "otro", "work": "Informe del vehículo"})[
            "work"
        ]
        == "Informe del vehículo"
    )


def test_everything_has_its_drawing():
    assert {*VEHICLES, *records.KINDS} <= set(ART)
    for name in ART:
        assert len({len(row) for row in ART[name].split()}) == 1, name
        assert f'id="{name}"' in symbol(name)
    assert all(color.startswith("#") for _, color in COLORS.values())
