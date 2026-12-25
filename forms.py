"""What people write in the forms of the vehicles and the expenses, checked before it is saved."""

from collections.abc import Mapping
from datetime import date

import figures
from icons import COLORS, VEHICLES

FUEL, UPKEEP, DUE, OTHER = "fuel", "upkeep", "due", "other"
# Kinds of expense, with their names and the group that decides which fields they have.
KINDS = {
    "repostaje": ("Repostaje", FUEL),
    "recarga": ("Recarga eléctrica", FUEL),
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
    "otro": ("Otro", OTHER),
}
FUELS = ("Diésel", "Gasolina", "Híbrido", "Eléctrico", "Gas", "Ninguno")
MAX_CENTS = 100_000_000
MAX_KM = 9_999_999
MAX_HUNDREDTHS = 1_000_000
MAX_PRICE = 100_000
MAX_SHORT = 80
MAX_LONG = 2000
MAX_PARTS = 40
FIRST_DAY = "1950-01-01"
LAST_DAY = "2100-01-01"
# The pump rounds the amount.
ROUNDING = 2


class Mistake(Exception):
    """Something in the form is wrong. Its text says what to do."""


def text(form: Mapping, field: str, name: str, limit: int = MAX_SHORT) -> str:
    """Return a text without spaces around it."""
    value = form.get(field, "").replace("\r\n", "\n").strip()
    if len(value) > limit:
        raise Mistake(f"{name}: escribe {limit} caracteres como mucho.")
    return value


def number(form: Mapping, field: str, name: str, decimals: int, highest: int) -> int | None:
    """Return a number without decimals, or None if it is empty."""
    written = form.get(field, "").strip()
    if not written:
        return None
    value = figures.parse(written, decimals)
    if value is None or value > highest:
        limit = f"{figures.show(highest, decimals)} como mucho"
        rule = f"con {decimals} decimales como mucho y sin letras" if decimals else "sin decimales ni letras"
        raise Mistake(f"{name}: escribe un número {rule}, {limit}.")
    return value


def day(form: Mapping, field: str, name: str) -> str | None:
    """Return a day, or None if it is empty."""
    written = form.get(field, "")
    if not written:
        return None
    try:
        value = date.fromisoformat(written).isoformat()
    except ValueError:
        value = ""
    if not FIRST_DAY <= value < LAST_DAY:
        raise Mistake(f"{name}: elige una fecha del calendario.")
    return value


def option(form: Mapping, field: str, name: str, options) -> str:
    """Return one of the options."""
    value = form.get(field, "")
    if value not in options:
        raise Mistake(f"{name}: elige una opción de la lista.")
    return value


def parts(form) -> list[list[str]]:
    """Return the pairs of name and value, without the empty ones."""
    pairs = list(zip(form.getlist("part"), form.getlist("detail"), strict=False))
    if len(pairs) > MAX_PARTS:
        raise Mistake(f"Ficha: apunta {MAX_PARTS} datos como mucho.")
    found = [[text({"part": one}, "part", "Ficha"), text({"detail": two}, "detail", "Ficha")] for one, two in pairs]
    if any(detail and not part for part, detail in found):
        raise Mistake("Ficha: pon nombre a cada dato, por ejemplo «Aceite».")
    return [pair for pair in found if pair[0]]


def vehicle(form) -> dict:
    """Return the vehicle of a form."""
    values = {
        "name": text(form, "name", "Nombre", 30),
        "icon": option(form, "icon", "Tipo", VEHICLES),
        "color": option(form, "color", "Color", COLORS),
        "plate": text(form, "plate", "Matrícula", 15).upper(),
        "fuel": option(form, "fuel", "Combustible", FUELS),
        "km": number(form, "km", "Kilómetros", 0, MAX_KM),
        "inspection_due": day(form, "inspection_due", "ITV"),
        "insurance_due": day(form, "insurance_due", "Seguro"),
        "insurer": text(form, "insurer", "Aseguradora"),
        "policy": text(form, "policy", "Póliza"),
        "parts": parts(form),
        "notes": text(form, "notes", "Notas", MAX_LONG),
    }
    if not values["name"]:
        raise Mistake("Nombre: escribe cómo llamas a este vehículo.")
    return values


def expense(form: Mapping, kind: str) -> dict:
    """Return the expense of a form. The fields that its kind does not have are empty."""
    group = KINDS[kind][1]
    is_fuel = group == FUEL
    values = {
        "kind": kind,
        "day": day(form, "day", "Fecha"),
        "cents": number(form, "amount", "Importe", 2, MAX_CENTS),
        "km": number(form, "km", "Kilómetros", 0, MAX_KM),
        "hundredths": number(form, "units", "Cantidad", 2, MAX_HUNDREDTHS) if is_fuel else None,
        "price": number(form, "price", "Precio", 3, MAX_PRICE) if is_fuel else None,
        "is_full": is_fuel and "is_full" in form,
        "work": text(form, "work", "Trabajo") if group == UPKEEP else "",
        "place": text(form, "place", "Sitio"),
        "note": text(form, "note", "Nota", MAX_LONG),
    }
    if not values["day"] or values["day"] > figures.today().isoformat():
        raise Mistake("Fecha: elige hoy o un día anterior.")
    if group == UPKEEP:
        # Some jobs are done at home, and only the history matters.
        values["cents"] = values["cents"] or 0
    if values["cents"] is None or (not values["cents"] and group != UPKEEP):
        raise Mistake("Importe: escribe cuánto has pagado.")
    return values


def doubt(values: Mapping, others: list[Mapping]) -> str | None:
    """Return what does not fit in an expense that could still be right."""
    if values["hundredths"] and values["price"]:
        expected = round(values["hundredths"] * values["price"] / 1000)
        if abs(expected - values["cents"]) > ROUNDING:
            return (
                f"Con esa cantidad y ese precio salen {figures.euros(expected)}, no {figures.euros(values['cents'])}."
            )
    if not values["km"]:
        return None
    read = [other for other in others if other["km"]]
    if any(other["day"] < values["day"] and other["km"] > values["km"] for other in read):
        return "Ya hay un gasto anterior con más kilómetros."
    if any(other["day"] > values["day"] and other["km"] < values["km"] for other in read):
        return "Ya hay un gasto posterior con menos kilómetros."
    return None


def due_day(form: Mapping, kind: str) -> str | None:
    """Return when the insurance or the inspection ends."""
    return day(form, "due", "Vence el") if KINDS[kind][1] == DUE else None


def written(values: Mapping) -> dict:
    """Return the fields of the form of a saved expense."""
    return {
        **values,
        "amount": figures.show(values["cents"], 2),
        "km": "" if values["km"] is None else figures.show(values["km"]),
        "units": "" if values["hundredths"] is None else figures.show(values["hundredths"], 2),
        "price": "" if values["price"] is None else figures.show(values["price"], 3),
    }
