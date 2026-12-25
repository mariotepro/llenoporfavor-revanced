"""Numbers and dates: how people write them, how they are shown and what is worked out from them."""

import re
from collections import Counter
from collections.abc import Iterable, Mapping
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

ZONE = ZoneInfo("Europe/Madrid")
MONTHS = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)
SHORT_MONTHS = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sept", "oct", "nov", "dic")
GROUPED = re.compile(r"\d{1,3}(\.\d{3})+", re.ASCII)
NUMBER = re.compile(r"\d{1,9}([.,]\d{1,3})?", re.ASCII)
CHART_MONTHS = 6
CHART_DOTS = 8
# The dots are worth a round number of euros.
CHART_STEP = 1000


def today() -> date:
    """Return the day in Spain, wherever the server is."""
    return datetime.now(ZONE).date()


def parse(text: str, decimals: int) -> int | None:
    """Read a number written the Spanish way, or with a decimal point. Return it without decimals: 1,43 is 143."""
    whole, comma, rest = "".join(text.split()).partition(",")
    if (comma or not decimals) and GROUPED.fullmatch(whole):
        whole = whole.replace(".", "")
    plain = whole + comma + rest
    if not NUMBER.fullmatch(plain):
        return None
    number = Decimal(plain.replace(",", ".")).scaleb(decimals)
    return int(number) if number == int(number) else None


def show(number: int, decimals: int = 0) -> str:
    """Write a number the Spanish way: 143 with two decimals is 1,43."""
    text = f"{Decimal(number).scaleb(-decimals):,.{decimals}f}"
    return text.translate(str.maketrans(",.", ".,"))


def euros(cents: int) -> str:
    """Write an amount. The space keeps the symbol in the same line."""
    return f"{show(cents, 2)}\N{NO-BREAK SPACE}€"


def show_day(day: str) -> str:
    """Write a day, with the year only if it is another one."""
    moment = date.fromisoformat(day)
    text = f"{moment.day} {SHORT_MONTHS[moment.month - 1]}"
    return text if moment.year == today().year else f"{text} {moment.year}"


def show_month(month: str) -> str:
    """Write a month such as 2026-12."""
    year, number = month.split("-")
    return f"{MONTHS[int(number) - 1].capitalize()} {year}"


def total(expenses: Iterable[Mapping]) -> int:
    """Add up the cents."""
    return sum(expense["cents"] for expense in expenses)


def add_up(expenses: Iterable[Mapping], field: str) -> list[tuple[str, int]]:
    """Return the cents for each value of a field, the highest first."""
    sums = Counter()
    for expense in expenses:
        sums[expense[field]] += expense["cents"]
    return sums.most_common()


def previous_month(month: str, back: int = 1) -> str:
    """Return the month that was some months before."""
    year, number = map(int, month.split("-"))
    months = year * 12 + number - 1 - back
    return f"{months // 12:04}-{months % 12 + 1:02}"


def chart(expenses: list[Mapping]) -> dict:
    """Return the last months as columns of dots, and how many euros a dot is."""
    this_month = today().isoformat()[:7]
    sums = Counter()
    for expense in expenses:
        sums[expense["day"][:7]] += expense["cents"]
    months = [previous_month(this_month, back) for back in reversed(range(CHART_MONTHS))]
    highest = max(sums[month] for month in months)
    dot = max(CHART_STEP, -(-highest // (CHART_DOTS * CHART_STEP)) * CHART_STEP)
    columns = [
        {
            "name": SHORT_MONTHS[int(month[5:]) - 1],
            "euros": show(round(sums[month] / 100)),
            "dots": max(1, round(sums[month] / dot)) if sums[month] else 0,
        }
        for month in months
    ]
    return {"columns": columns, "dot": show(dot // 100), "height": CHART_DOTS}


def versus_last_month(expenses: list[Mapping]) -> tuple[str, str] | None:
    """Compare this month with the previous one up to the same day."""
    now = today()
    this_month = now.isoformat()[:7]
    last_month = previous_month(this_month)
    before = [e for e in expenses if e["day"].startswith(last_month) and int(e["day"][8:]) <= now.day]
    if not before:
        return None
    change = total(e for e in expenses if e["day"].startswith(this_month)) - total(before)
    amount = f"{show(round(abs(change) / 100))}\N{NO-BREAK SPACE}€"
    side = "más" if change > 0 else "menos"
    return "Lo mismo" if amount.startswith("0") else f"{amount} {side}", MONTHS[int(last_month[5:]) - 1]


def consumption(expenses: Iterable[Mapping]) -> list[tuple[int, int]]:
    """Return the hundredths of a liter and the kilometers between each two full tanks of one vehicle."""
    fills = sorted((e for e in expenses if e["kind"] == "repostaje" and e["km"]), key=lambda e: e["km"])
    trips, used, start = [], 0, None
    for fill in fills:
        used += fill["hundredths"] or 0
        if not fill["is_full"]:
            continue
        if start is not None and used and fill["km"] > start:
            trips.append((used, fill["km"] - start))
        used, start = 0, fill["km"]
    return trips


def per_100_km(trips: list[tuple[int, int]]) -> str | None:
    """Return the liters for each 100 kilometers of some trips."""
    if not trips:
        return None
    # Hundredths of a liter for each kilometer are liters for each 100 kilometers.
    return show(round(sum(used for used, _ in trips) * 10 / sum(km for _, km in trips)), 1)
