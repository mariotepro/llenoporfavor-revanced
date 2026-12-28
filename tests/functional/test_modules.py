"""Tests of what the phone works out: numbers, forms and the changes that wait to be sent."""

import threading

import pytest
from conftest import CAR, TOLL
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

import records
import web
from store import Store

NOW = "2027-01-15"
CALL = "async ([file, name, values]) => (await import(`/static/${file}.js`))[name](...values)"
COPY = """async ([server, steps]) => {
    const tools = await import("/static/copy.js");
    const copy = {...tools.emptyCopy({id: 1}), vehicles: [], expenses: [], ...server};
    const done = steps.map(([name, ...values]) => tools[name](copy, ...values));
    return {copy, done, view: tools.view(copy)};
}"""
SPACE = "\N{NO-BREAK SPACE}"


@pytest.fixture(scope="module")
def page(tmp_path_factory):
    """Page that can use the files of the app, without any session."""
    app = web.create_app(Store(str(tmp_path_factory.mktemp("data") / "lleno.db")), "only for the tests")
    server = make_server("127.0.0.1", 0, app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.route("**/sesion", lambda route: route.abort())
        page.goto(f"http://127.0.0.1:{server.server_port}/app")
        yield page
        browser.close()
    server.shutdown()


@pytest.fixture
def figures(page):
    """Use a function of figures.js."""
    return lambda name, *values: page.evaluate(CALL, ["figures", name, values])


@pytest.fixture
def forms(page):
    """Use a function of forms.js, and return the text of the mistake if there is one."""
    script = f"(all) => ({CALL})(all).catch((error) => error.message)"
    return lambda name, *values: page.evaluate(script, ["forms", name, values])


@pytest.fixture
def phone(page):
    """Do several things with a copy of the data and return how it ends."""
    return lambda server, *steps: page.evaluate(COPY, [server, steps])


def expense(day="2027-01-10", cents=1000, **values):
    """Expense of a phone."""
    empty = {"kind": "repostaje", "km": None, "hundredths": None, "price": None, "is_full": True}
    return {"day": day, "cents": cents, **empty, "work": "", "place": "", "note": "", **values}


TIRE = "Neumáticos\nOpenbikes\nNeumático Dunlop 120-70/17, 1 unidad"
OIL = "Mantenimiento\nAceite y filtros\nTaller\nAceite 5W30, 5 litros\nBujías"


@pytest.mark.parametrize(
    ("text", "wanted", "is_found"),
    [
        (TIRE, "cambiar rueda", True),
        (TIRE, "Cambio de las ruedas", True),
        (TIRE, "cubiertas dunlop", True),
        (TIRE, "neum", True),
        (TIRE, "120-70/17", True),
        (TIRE, "cambiar aceite", False),
        (TIRE, "rueda michelin", False),
        (OIL, "bujia", True),
        (OIL, "sustitución del filtro", True),
        (OIL, "5w30", True),
        (OIL, "rueda", False),
        (OIL, "cambio", False),
        ("Reparación\nCambio de batería", "cambiar", True),
        ("Reparación\nCambio de batería", "reparar baterias", True),
        ("Lámpara de cruce", "bombillas", True),
        ("Escobillas", "limpiaparabrisas", True),
        (OIL, " ", True),
    ],
)
def test_search_with_other_words(figures, text, wanted, is_found):
    assert figures("matches", text, wanted) is is_found


def test_only_the_lines_that_match_are_shown(figures):
    assert figures("excerpt", "Válvula\nNeumático Dunlop\nEquilibrado", "cambiar rueda") == "Neumático Dunlop"
    assert figures("excerpt", "Válvula", "") == ""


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
        ("12,340", 2, 1234),
        ("-1", 2, None),
        ("1e5", 2, None),
        ("NaN", 2, None),
        ("٣", 0, None),
        ("1,234.56", 2, None),
        ("1,2,3", 2, None),
        ("9" * 5000, 2, None),
        ("", 2, None),
    ],
)
def test_parse(figures, text, decimals, number):
    assert figures("parse", text, decimals) == number


def test_show(figures):
    assert figures("euros", 123456789) == f"1.234.567,89{SPACE}€"
    assert figures("show", 1429, 3) == "1,429"
    assert figures("show", 1429) == "1.429"
    assert figures("showDay", "2027-01-02", NOW) == "2 ene"
    assert figures("showDay", "2026-09-30", NOW) == "30 sept 2026"
    assert figures("showMonth", "2026-12") == "Diciembre 2026"
    assert figures("showLongDay", "2027-01-02", NOW) == "Sábado, 2 de enero"
    assert figures("showLongDay", "2026-09-30", NOW) == "Miércoles, 30 de septiembre de 2026"
    assert figures("dayBefore", "2027-01-01") == "2026-12-31"


def test_days_left(figures):
    # The clocks change between both days.
    assert figures("daysLeft", "2027-04-15", NOW) == 90
    assert figures("daysLeft", "2027-01-14", NOW) == -1


@pytest.mark.parametrize(
    ("month", "back", "previous"), [("2027-01", 1, "2026-12"), ("2027-01", 0, "2027-01"), ("2027-01", 13, "2025-12")]
)
def test_previous_month(figures, month, back, previous):
    assert figures("previousMonth", month, back) == previous


def test_what_was_spent_lately(figures):
    days = ("2027-01-15", "2026-12-17", "2026-12-16", "2026-01-16", "2026-01-15", "2027-01-16")
    fills = [expense(day, 10**index) for index, day in enumerate(days)]
    assert [figures("spentIn", fills, length, "2027-01-15") for length in (30, 365)] == [11, 1111]
    assert figures("spentIn", [expense(is_before=True)], 365, NOW) == 0


def test_chart(figures):
    drawn = figures("chart", [expense(cents=8001), expense("2026-12-31", 100), expense("2026-07-31", 999999)], NOW)
    assert [column["name"] for column in drawn["columns"]] == ["ago", "sept", "oct", "nov", "dic", "ene"]
    assert [column["dots"] for column in drawn["columns"]] == [0, 0, 0, 0, 1, 4]
    assert [column["amount"] for column in drawn["columns"]][-2:] == ["1", "80"]
    assert drawn["dot"] == "20"
    assert drawn["cents"] == 8101
    assert all(column["dots"] == 0 for column in figures("chart", [], NOW)["columns"])


@pytest.mark.parametrize(
    ("before", "now", "words"),
    [
        (5000, 8000, f"30{SPACE}€ más"),
        (8000, 5000, f"30{SPACE}€ menos"),
        (8000, 8010, "Lo mismo"),
        (110000, 10000, f"1.000{SPACE}€ menos"),
    ],
)
def test_versus_last_month(figures, before, now, words):
    expenses = [expense(cents=now), expense("2026-12-15", before), expense("2026-12-16", 999)]
    assert figures("versusLastMonth", expenses, NOW) == [words, "diciembre"]


def test_nothing_to_compare_with(figures):
    assert figures("versusLastMonth", [expense(), expense("2026-12-16")], NOW) is None


def test_the_price_of_the_liter(figures):
    old = expense("2026-01-01", 1000, vehicle="car", hundredths=5000)
    fills = [
        expense("2027-01-10", 7474, vehicle="car", hundredths=5230),
        expense("2027-01-09", 9999, vehicle="bike"),
        expense("2027-01-08", 5000, vehicle="car"),
        expense("2027-01-01", 7000, vehicle="car", hundredths=5000),
    ]
    prices = [
        {"day": "2027-01-10", "vehicle": "car", "price": 1429},
        {"day": "2027-01-01", "vehicle": "car", "price": 1400},
    ]
    assert figures("literPrices", [*fills, old], NOW) == {"last": prices[0], "first": prices[1]}
    assert figures("literPrices", fills[:1], NOW) == {"last": prices[0], "first": None}
    assert figures("literPrices", [], NOW).get("last") is None


@pytest.mark.parametrize("hundredths", [822, None])
def test_the_price_of_the_pump_is_the_exact_one(figures, hundredths):
    fills = [expense(cents=986, vehicle="car", hundredths=hundredths, price=1199)]
    assert figures("literPrices", fills, NOW)["last"]["price"] == 1199


DAYS = ("2027-01-01", "2027-01-02", "2027-01-03")


def fill(km, hundredths, is_full=True, **values):
    """Refuelling."""
    return expense(km=km, hundredths=hundredths, is_full=is_full, **values)


@pytest.mark.parametrize(
    ("fills", "trips"),
    [
        ([], []),
        ([fill(1000, 5000)], []),
        ([fill(2000, 6000), fill(1000, 5000)], [[6000, 1000]]),
        ([fill(1000, 5000), fill(1500, 2000, False), fill(2000, 4000)], [[6000, 1000]]),
        ([fill(900, 700, False), fill(1000, 5000), fill(2000, 4000)], [[4000, 1000]]),
        ([fill(1000, 5000), fill(1000, 4000)], []),
        ([fill(1000, 5000), fill(2000, None)], []),
        ([fill(1000, 5000), fill(None, 4000), fill(2000, 4000, kind="peaje")], []),
        # What was poured without writing the kilometers, or the liters, was also used.
        ([fill(1000, 5000, day=DAYS[0]), fill(None, 3000, day=DAYS[1]), fill(2000, 4000, day=DAYS[2])], [[7000, 1000]]),
        ([fill(1000, 5000), fill(1500, None, False), fill(2000, 4000), fill(3000, 5000)], [[5000, 1000]]),
    ],
)
def test_consumption(figures, fills, trips):
    assert figures("consumption", fills) == trips


def test_the_kilometers_since_the_previous_refueling(figures):
    fills = [fill(1000, 5000), fill(1500, 3000, False), fill(1500, 3000), fill(2100, 3000)]
    assert [one["since"] for one in figures("refuelings", fills)] == [None, 500, None, 600]
    # The second reading is a mistake.
    fills = [fill(1500, 3000, day=DAYS[0]), fill(500, 3000, day=DAYS[1]), fill(1600, 3000, day=DAYS[2])]
    assert [one["since"] for one in figures("refuelings", fills)] == [None, None, 100]


def test_the_chart_of_kilometers(figures):
    fills = [{"day": day, "since": km} for day, km in (("2026-12-01", None), ("2026-12-20", 850), ("2027-01-10", 90))]
    drawn = figures("kilometersChart", fills, NOW)
    assert [(column["amount"], column["dots"]) for column in drawn["columns"]][-2:] == [("850", 8), ("90", 1)]
    assert (drawn["dot"], drawn["total"]) == ("110", 940)


@pytest.fixture
def costs(page):
    """Use a function of costs.js."""
    return lambda name, *values: page.evaluate(CALL, ["costs", name, values])


def test_the_real_cost_of_a_kilometer(costs):
    expenses = [
        fill(1000, 5000, day="2026-03-01", cents=7000),
        fill(3000, 6000, day="2026-12-01", cents=9000),
        expense("2026-05-01", 30000, kind="seguro"),
        expense("2026-06-01", 5000, kind="revision", km=2000),
        expense("2026-07-01", 1000, kind="otro"),
        # None of these is for those kilometers.
        expense("2026-04-01", 900000, kind="compra"),
        expense("2026-05-01", 40000, kind="seguro", is_before=True),
        expense("2027-01-10", 8000, kind="multa"),
        fill(500, 5000, day="2026-01-15", cents=7000),
    ]
    cost = costs("realCost", expenses, NOW)
    assert cost["groups"] == [["Papeles", 1500], ["Combustible", 450], ["Taller", 250], ["En ruta", 50]]
    assert (cost["km"], cost["cents"], cost["each"], cost["hundredths"]) == (2000, 45000, 2250, 6000)
    assert (cost["since"], cost["days"]) == ("2026-03-01", 275)
    assert costs("perKm", cost) == f"0,23{SPACE}€"


@pytest.mark.parametrize(
    "expenses",
    [
        [],
        [fill(1000, 5000)],
        [fill(1000, 5000), fill(1000, 5000)],
        # Without a day between them, nobody knows what was paid for those kilometers.
        [fill(1000, 5000), fill(2000, 5000)],
    ],
)
def test_without_two_odometers_there_is_no_cost(costs, expenses):
    assert costs("realCost", expenses, NOW) is None


@pytest.mark.parametrize(
    ("used", "odd"),
    [
        ([50, 50, 50, 70], [0, 0, 0, 40]),
        ([50, 50, 50, 57, 40], [0, 0, 0, 0, -20]),
        ([50, 50, 70], [0, 0, 0]),
        ([50, 50, None, 50, 70], [0, 0, 0, 0, 40]),
    ],
)
def test_what_is_not_normal(costs, used, odd):
    assert costs("oddities", [{"trip": one and [one, 10]} for one in used]) == odd


def test_liters_for_each_100_km(figures):
    assert figures("per100Km", [[5230, 934]]) == "5,6"
    assert figures("per100Km", [[6000, 1000], [4000, 1000]]) == "5,0"
    assert figures("per100Km", []) is None


TYPED = {"name": " Passat ", "icon": "berlina", "color": "rojo", "fuel": "Diésel", "plate": "0000 bbb"}


def test_a_vehicle_of_the_form(forms):
    own = {name: CAR[name] for name in ("name", "icon", "color", "plate", "fuel", "km", "bought_on")}
    fields = {**TYPED, "km": "212.000", "bought_on": "2024-03-01"}
    expected = {**own, "plate": "0000 BBB", "km": 212000, "bought_on": "2024-03-01"}
    assert forms("vehicleOf", fields) == expected


def test_what_is_changed_little_by_little(forms):
    insurance = {"insurance_due": "2027-05-01", "insurer": " Ejemplo ", "policy": ""}
    assert forms("insuranceOf", insurance) == {**insurance, "insurer": "Ejemplo"}
    assert forms("inspectionOf", {"inspection_due": ""}) == {"inspection_due": None}
    assert forms("notesOf", {"notes": "Uno\r\ndos"}) == {"notes": "Uno\ndos"}
    assert forms("partOf", {"part": "Aceite", "detail": "5W-30"}) == ["Aceite", "5W-30"]


@pytest.mark.parametrize(
    ("reader", "wrong", "problem"),
    [
        ("vehicleOf", {"name": " "}, "Nombre: escribe cómo llamas"),
        ("vehicleOf", {"name": "x" * 31}, "Nombre: escribe 30 caracteres"),
        ("vehicleOf", {"km": "muchos"}, "Kilómetros: escribe un número sin decimales ni letras, 9.999.999 como mucho."),
        ("vehicleOf", {"km": "10000000"}, "Kilómetros: escribe un número"),
        ("vehicleOf", {"bought_on": "ayer"}, "Lo compraste el: elige una fecha"),
        ("insuranceOf", {"insurance_due": "mañana"}, "Seguro: elige una fecha"),
        ("inspectionOf", {"inspection_due": "2100-01-01"}, "ITV: elige una fecha"),
        ("inspectionOf", {"inspection_due": "1949-12-31"}, "ITV: elige una fecha"),
        ("inspectionOf", {"inspection_due": "2027-13-01"}, "ITV: elige una fecha"),
        ("notesOf", {"notes": "x" * 2001}, "Notas: escribe 2000 caracteres"),
        ("partOf", {"part": " ", "detail": "5W-30"}, "Qué es: escribe el nombre"),
    ],
)
def test_a_vehicle_with_a_mistake(forms, reader, wrong, problem):
    assert forms(reader, {**TYPED, **wrong}).startswith(problem)


FUEL = {"day": NOW, "amount": "74,74", "units": "52,30", "price": "1,429", "km": "213.716", "is_full": "on"}


def test_an_expense_of_the_form(forms):
    saved = expense(NOW, 7474, km=213716, hundredths=5230, price=1429)
    assert forms("expenseOf", FUEL, "repostaje", NOW) == saved
    written = forms("written", {**saved, "km": None})
    assert (written["amount"], written["units"], written["price"], written["km"]) == ("74,74", "52,30", "1,429", "")
    other = forms("expenseOf", {**FUEL, "work": "Aceite"}, "peaje", NOW)
    assert (other["hundredths"], other["price"], other["is_full"], other["work"]) == (None, None, False, "")
    assert forms("expenseOf", {"day": NOW, "work": "Cambio de ruedas"}, "neumaticos", NOW)["cents"] == 0
    assert forms("expenseOf", {**FUEL, "work": "Informe"}, "otro", NOW)["work"] == "Informe"


@pytest.mark.parametrize(
    ("kind", "wrong", "problem"),
    [
        ("peaje", {"amount": ""}, "Importe: escribe cuánto has pagado, por ejemplo 45,50."),
        ("peaje", {"amount": "0"}, "Importe: escribe cuánto has pagado, por ejemplo 45,50."),
        ("otro", {"work": " "}, "Qué es: escribe qué has pagado"),
        ("peaje", {"amount": "diez"}, "Importe: escribe un número con 2 decimales como mucho y sin letras"),
        ("peaje", {"amount": "1000000,01"}, "Importe: escribe un número"),
        ("peaje", {"day": ""}, "Fecha: elige hoy o un día anterior."),
        ("peaje", {"day": "2027-01-16"}, "Fecha: elige hoy o un día anterior."),
        ("peaje", {"place": "x" * 81}, "Sitio: escribe 80 caracteres"),
        ("repostaje", {"units": "x"}, "Litros: escribe un número"),
        ("repostaje", {"price": "1,4299"}, "€ por litro: escribe un número con 3 decimales"),
    ],
)
def test_an_expense_with_a_mistake(forms, kind, wrong, problem):
    assert forms("expenseOf", {**FUEL, **wrong}, kind, NOW).startswith(problem)


@pytest.mark.parametrize(
    ("typed", "price"),
    [
        ({"amount": "74,74", "units": "52,30"}, "1,429"),
        ({"amount": "74,74", "units": "0"}, ""),
        ({"amount": "74,74", "units": "x"}, ""),
        ({"units": "52,30"}, ""),
        ({}, ""),
    ],
)
def test_what_a_liter_costs(forms, typed, price):
    assert forms("literPrice", typed) == price


def test_when_it_ends(forms):
    assert forms("dueOf", {"due": "2028-01-01"}, "itv") == "2028-01-01"
    assert forms("dueOf", {"due": "2028-01-01"}, "peaje") is None
    assert forms("dueOf", {"due": "nunca"}, "itv").startswith("Vence el: elige una fecha")


@pytest.mark.parametrize(("cents", "is_strange"), [(7476, False), (7477, True), (7472, False), (7471, True)])
def test_the_pump_may_round(forms, cents, is_strange):
    problem = forms("doubt", expense(cents=cents, hundredths=5230, price=1429), [])
    assert ("salen 74,74" in problem) is is_strange


@pytest.mark.parametrize(
    ("day", "km", "problem"),
    [
        ("2027-01-11", 999, "Ya hay un gasto anterior con más kilómetros."),
        ("2027-01-11", 1000, ""),
        ("2027-01-01", 1001, "Ya hay un gasto posterior con menos kilómetros."),
        ("2027-01-01", 1000, ""),
        ("2027-01-10", 5, ""),
        ("2027-01-11", None, ""),
    ],
)
def test_kilometers_out_of_order(forms, day, km, problem):
    assert forms("doubt", expense(day, km=km), [expense(km=1000), expense()]) == problem


@pytest.mark.parametrize(
    ("kind", "first", "second", "useful"),
    [
        ("repostaje", {"km": 1000, "hundredths": 700}, {"km": 2000, "hundredths": 5600}, "Has gastado 5,6 litros"),
        ("repostaje", {"km": 1000}, {"km": 2000, "hundredths": 5600, "is_full": False}, ""),
        ("neumaticos", {"km": 1000}, {"km": 41500}, "El anterior fue hace 40.500 km."),
        ("neumaticos", {"km": 1000}, {}, ""),
        ("neumaticos", {"work": "Pinchazo", "km": 1000}, {"work": "Cambio de ruedas", "km": 2000}, ""),
        ("seguro", {"cents": 38900}, {"cents": 40215}, f"Son 13,15{SPACE}€ más que el recibo anterior."),
        ("seguro", {"cents": 38900}, {"cents": 38000}, f"Son 9,00{SPACE}€ menos que el recibo anterior."),
        ("seguro", {"cents": 38900}, {"cents": 38900}, ""),
        ("seguro", {"cents": 38900}, {"cents": 30000, "day": "2026-12-01"}, ""),
        ("peaje", {}, {"cents": 2000}, ""),
    ],
)
def test_something_useful_after_saving(forms, kind, first, second, useful):
    before = [expense("2027-01-01", **{"kind": kind, **first}), expense("2026-12-20", kind=kind, cents=1)]
    told = forms("somethingUseful", expense(**{"kind": kind, **second}), before)
    assert told.startswith(useful)
    assert bool(told) is bool(useful)


@pytest.mark.parametrize(
    ("said", "kind", "look"),
    [
        ({}, "repostaje", set()),
        ({"doubtful": ["place"]}, "repostaje", {"place"}),
        ({"km": ""}, "repostaje", {"km"}),
        ({"amount": "80"}, "repostaje", {"units", "price", "amount"}),
        ({"km": "5"}, "repostaje", {"km"}),
        ({"day": ""}, "repostaje", {"day", "amount", "due"}),
        ({}, "seguro", {"due"}),
        ({}, "mantenimiento", {"work"}),
        ({}, "otro", {"work", "day", "amount", "due"}),
        ({"units": "", "price": "", "km": ""}, "peaje", set()),
        ({"price": ""}, "repostaje", set()),
    ],
)
def test_only_what_is_not_clear_is_open(forms, said, kind, look):
    others = [expense("2027-01-01", km=1000)]
    assert set(forms("toCheck", {**FUEL, **said}, kind, others, NOW)["look"]) == look


def saved(kind, code, **values):
    """Something as the server returns it."""
    return {**(CAR if kind == "vehicle" else TOLL), "code": code, "version": "one", **values}


@pytest.mark.parametrize(("bought_on", "marks"), [(None, [0, 0]), ("2027-01-10", [0, 1]), ("2027-01-11", [1, 1])])
def test_what_another_owner_paid_is_marked(phone, bought_on, marks):
    expenses = [saved("expense", "first", day="2027-01-09"), saved("expense", "second", day="2027-01-10")]
    end = phone({"vehicles": [saved("vehicle", "car", bought_on=bought_on)], "expenses": expenses})
    assert [(e["code"], e["is_before"]) for e in end["view"]["expenses"]] == [("second", marks[0]), ("first", marks[1])]
    assert end["copy"]["expenses"] == expenses


def test_what_another_owner_paid_does_not_add_up(figures):
    expenses = [expense(kind="itv"), expense(kind="itv", is_before=True), expense("2026-12-10", 9000, is_before=True)]
    assert figures("total", expenses) == 1000
    assert figures("addUp", expenses, "kind") == [["itv", 1000]]
    assert [column["amount"] for column in figures("chart", expenses, NOW)["columns"]][-2:] == ["0", "10"]
    assert figures("versusLastMonth", expenses, NOW) is None


SERVER = {"vehicles": [saved("vehicle", "car")], "expenses": [saved("expense", "toll"), saved("expense", "other")]}
NEW_TOLL = {"type": "expense", "code": "new", "value": {**TOLL, "km": 9000}, "seen": ""}


def test_what_is_added_changed_and_deleted_is_seen_at_once(phone):
    end = phone(
        SERVER,
        ["change", NEW_TOLL],
        ["change", {"type": "expense", "code": "toll", "value": {**TOLL, "cents": 1}, "seen": "one"}],
        ["change", {"type": "expense", "code": "other", "value": None, "seen": "one"}],
    )
    assert [(e["code"], e["cents"]) for e in end["view"]["expenses"]] == [("new", 640), ("toll", 1)]
    assert (end["view"]["vehicles"][0]["last_km"], end["view"]["vehicles"][0]["uses"]) == (9000, 2)
    assert end["copy"]["expenses"] == SERVER["expenses"]


def test_a_change_goes_back(phone):
    changed = {"type": "expense", "code": "toll", "value": {**TOLL, "cents": 1}, "seen": "one"}
    for one, after in ((NEW_TOLL, SERVER["expenses"]), (changed, SERVER["expenses"])):
        first = phone(SERVER, ["changeBack", one])
        end = phone(first["copy"], ["change", first["done"][0]])
        assert {(e["code"], e["cents"]) for e in end["view"]["expenses"]} == {(e["code"], e["cents"]) for e in after}
        # The server only accepts it over what this phone had saved.
        assert end["copy"]["changes"][0]["bases"] == [one["seen"]]


def test_the_latest_day_goes_first(phone):
    old = {**NEW_TOLL, "value": {**TOLL, "day": "2020-01-01"}}
    assert [e["code"] for e in phone(SERVER, ["change", old])["view"]["expenses"]] == ["other", "toll", "new"]


def test_several_changes_of_the_same_are_sent_as_one(phone, page):
    first = phone(SERVER, ["change", NEW_TOLL])["copy"]
    again = {**NEW_TOLL, "value": TOLL, "seen": first["changes"][0]["version"]}
    [change] = phone(first, ["change", again])["copy"]["changes"]
    assert change["bases"] == [""]
    sent = phone(first, ["toSend"])["copy"]
    [change] = phone(sent, ["change", again])["copy"]["changes"]
    # The server may have received the first one.
    assert change["bases"] == ["", first["changes"][0]["version"]]


def test_the_answer_of_the_server(phone):
    waiting = phone(SERVER, ["change", NEW_TOLL], ["toSend"])
    sent = waiting["done"][1]
    answer = {"results": ["saved"], "digest": "x", "data": {**SERVER, "expenses": []}}
    end = phone(waiting["copy"], ["receive", sent, answer])["copy"]
    assert (end["changes"], end["expenses"], end["digest"]) == ([], [], "x")
    same = phone(waiting["copy"], ["receive", sent, {**answer, "data": None}])["copy"]
    assert same["expenses"] == SERVER["expenses"]


def test_what_changes_while_it_is_sent_is_sent_later(phone):
    waiting = phone(SERVER, ["change", NEW_TOLL], ["toSend"])
    [sent] = waiting["done"][1]
    again = {**NEW_TOLL, "value": TOLL, "seen": sent["version"]}
    steps = [["change", again], ["receive", [sent], {"results": ["saved"], "digest": "x", "data": None}]]
    [change] = phone(waiting["copy"], *steps)["copy"]["changes"]
    assert change["bases"] == [sent["version"]]
    assert change["problem"] is None


@pytest.fixture
def conflict(phone):
    """Return the copy after the server refuses to overwrite an expense."""
    mine = {"type": "expense", "code": "toll", "value": {**TOLL, "cents": 1}, "seen": "one"}
    waiting = phone(SERVER, ["change", mine], ["toSend"])

    def receive(**theirs):
        data = {**SERVER, "expenses": [saved("expense", "toll", **{"version": "theirs", **theirs})]}
        answer = {"results": ["conflict"], "digest": "x", "data": data}
        return phone(waiting["copy"], ["receive", waiting["done"][1], answer])["copy"]

    return receive


def test_a_conflict_waits_for_the_person(phone, conflict):
    copy = conflict(cents=2)
    assert copy["changes"][0]["problem"] == "conflict"
    assert phone(copy, ["toSend"])["done"] == [[]]
    this = {"type": "expense", "code": "toll"}
    [mine] = phone(copy, ["keepMine", this], ["toSend"])["done"][1]
    assert (mine["bases"], mine["value"]["cents"]) == (["theirs"], 1)
    other = phone(copy, ["keepOther", this])
    assert other["copy"]["changes"] == []
    assert other["view"]["expenses"][0]["cents"] == 2


def test_the_same_change_in_two_phones_is_not_a_conflict(conflict):
    assert conflict(cents=1)["changes"] == []


def test_a_deleted_vehicle_takes_its_expenses(phone):
    end = phone(
        SERVER,
        ["change", NEW_TOLL],
        ["change", {"type": "expense", "code": "toll", "value": None, "seen": "one"}],
        ["change", {"type": "vehicle", "code": "car", "value": None, "seen": "one"}],
        ["toSend"],
    )
    assert end["view"] == {"vehicles": [], "expenses": []}
    [sent] = end["done"][3]
    assert (sent["type"], sent["value"], sent["expenses"]) == ("vehicle", None, 2)


def test_only_some_changes_go_at_a_time(phone):
    many = [["change", {**NEW_TOLL, "code": f"{i}"}] for i in range(25)]
    assert len(phone(SERVER, *many, ["toSend"])["done"][-1]) == 20


@pytest.mark.parametrize(
    ("text", "drawn", "has_band"),
    [
        ("0000BBB", "0000 BBB", True),
        ("0000-BBB", "0000 BBB", True),
        ("X-0000-XX", "X-0000-XX", False),
        ("0000 AAA", "0000 AAA", False),
    ],
)
def test_only_the_plates_with_a_known_shape_have_the_blue_band(page, text, drawn, has_band):
    script = f"""async (values) => {{
        const plate = await ({CALL})(values);
        return [plate.querySelector(".number").textContent, Boolean(plate.querySelector(".band"))];
    }}"""
    # A plate is an element, which cannot leave the page.
    assert page.evaluate(script, ["parts", "plate", [text]]) == [drawn, has_band]


def test_every_kind_can_be_chosen(page):
    chosen = page.evaluate("async () => Object.values((await import('/static/catalog.js')).KIND_GROUPS).flat()")
    assert sorted([*chosen, "repostaje"]) == sorted(records.KINDS)
