"""Numbers and dates: how people write them and how they are shown."""

import re
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

ZONE = ZoneInfo("Europe/Madrid")
GROUPED = re.compile(r"\d{1,3}(\.\d{3})+", re.ASCII)
NUMBER = re.compile(r"\d{1,9}([.,]\d{1,3})?", re.ASCII)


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
