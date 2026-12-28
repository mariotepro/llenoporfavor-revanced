"""Vehicles and expenses as the phones send them, checked before they are saved."""

from datetime import date, timedelta

import figures
from icons import COLORS, VEHICLES

FUEL, UPKEEP, DUE, OTHER, UNNAMED = "fuel", "upkeep", "due", "other", "unnamed"
# The name of these kinds is not enough to know what was paid.
EXPLAINED = (UPKEEP, UNNAMED)
# Kinds of expense, with their names and the group that decides which fields they have.
KINDS = {
    "repostaje": ("Repostaje", FUEL),
    "mantenimiento": ("Mantenimiento", UPKEEP),
    "reparacion": ("Reparación", UPKEEP),
    "revision": ("Revisión", UPKEEP),
    "neumaticos": ("Neumáticos", UPKEEP),
    "seguro": ("Seguro", DUE),
    "itv": ("ITV", DUE),
    "impuesto": ("Impuesto", OTHER),
    "peaje": ("Peaje", OTHER),
    "parking": ("Parking", OTHER),
    "multa": ("Multa", OTHER),
    "compra": ("Compra", OTHER),
    "otro": ("Otro", UNNAMED),
}
FUELS = ("Diésel", "Gasolina", "Híbrido", "Eléctrico", "Gas", "Ninguno")
# The phones apply the same limits, so that they can explain what is wrong without coverage.
LIMITS = {
    "cents": 100_000_000,
    "km": 9_999_999,
    "hundredths": 1_000_000,
    "price": 100_000,
    "code": 40,
    "name": 30,
    "plate": 15,
    "short": 80,
    "long": 2000,
    "parts": 40,
    "photos": 5,
}
FIRST_DAY = "1950-01-01"
LAST_DAY = "2100-01-01"


class Wrong(Exception):
    """The data are not those of the app. The reason is only for the log."""


def text(value: dict, field: str, limit: str) -> str:
    """Return a text that is not too long."""
    found = value.get(field)
    if not isinstance(found, str) or len(found) > LIMITS[limit]:
        raise Wrong(field)
    return found


def whole(value: dict, field: str) -> int | None:
    """Return a whole number, or None if it is empty."""
    found = value.get(field)
    # True is a number for Python.
    if found is not None and (type(found) is not int or not 0 <= found <= LIMITS[field]):
        raise Wrong(field)
    return found


def day(value: dict, field: str) -> str | None:
    """Return a day such as 2026-12-31, or None if it is empty."""
    found = value.get(field)
    if found is None:
        return None
    try:
        is_day = date.fromisoformat(found).isoformat() == found
    except (TypeError, ValueError):
        is_day = False
    if not is_day or not FIRST_DAY <= found < LAST_DAY:
        raise Wrong(field)
    return found


def option(value: dict, field: str, options) -> str:
    """Return one of the options."""
    found = value.get(field)
    if not isinstance(found, str) or found not in options:
        raise Wrong(field)
    return found


def parts(value: dict) -> list[list[str]]:
    """Return the pairs of name and value."""
    pairs = value.get("parts")
    if not isinstance(pairs, list) or len(pairs) > LIMITS["parts"]:
        raise Wrong("parts")
    if not all(isinstance(pair, list) and len(pair) == 2 for pair in pairs):
        raise Wrong("parts")
    return [[text({"part": one}, "part", "short") for one in pair] for pair in pairs]


def photos(value: dict) -> list[str] | None:
    """Return the codes of the photos, or None if the phone has an old version of the app that does not know them."""
    codes = value.get("photos")
    if codes is None:
        return None
    if not isinstance(codes, list) or len(codes) > LIMITS["photos"]:
        raise Wrong("photos")
    return [text({"photos": code}, "photos", "code") for code in codes]


def vehicle(value: dict) -> dict:
    """Return the data of a vehicle."""
    if not text(value, "name", "name"):
        raise Wrong("name")
    found = {
        "name": value["name"],
        "icon": option(value, "icon", VEHICLES),
        "color": option(value, "color", COLORS),
        "plate": text(value, "plate", "plate"),
        "fuel": option(value, "fuel", FUELS),
        "km": whole(value, "km"),
        "inspection_due": day(value, "inspection_due"),
        "insurance_due": day(value, "insurance_due"),
        "insurer": text(value, "insurer", "short"),
        "policy": text(value, "policy", "short"),
        "parts": parts(value),
        "notes": text(value, "notes", "long"),
    }
    # The phones with an old version of the app do not know these, and must not delete them.
    if "bought_on" in value:
        found["bought_on"] = day(value, "bought_on")
    if "photo" in value:
        found["photo"] = text(value, "photo", "code")
    return found


def expense(value: dict) -> dict:
    """Return the data of an expense. The fields that its kind does not have are empty."""
    kind = option(value, "kind", KINDS)
    group = KINDS[kind][1]
    is_fuel = group == FUEL
    paid, cents = day(value, "day"), whole(value, "cents")
    # Somewhere in the world it may already be tomorrow.
    if paid is None or paid > (figures.today() + timedelta(days=1)).isoformat():
        raise Wrong("day")
    # Some jobs are done at home, and only the history matters.
    if cents is None or (not cents and group != UPKEEP):
        raise Wrong("cents")
    return {
        "vehicle": text(value, "vehicle", "code"),
        "kind": kind,
        "day": paid,
        "cents": cents,
        "km": whole(value, "km"),
        "hundredths": whole(value, "hundredths") if is_fuel else None,
        "price": whole(value, "price") if is_fuel else None,
        "is_full": is_fuel and value.get("is_full") is True,
        "work": text(value, "work", "short") if group in EXPLAINED else "",
        "place": text(value, "place", "short"),
        "note": text(value, "note", "long"),
        "photos": photos(value),
    }
