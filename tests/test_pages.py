"""Tests of the vehicles and the expenses."""

import re

import pytest
from conftest import CAR, ago

import forms
from garage import Garage
from icons import ART, COLORS, VEHICLES, icon

pytestmark = pytest.mark.usefixtures("today")


def test_the_first_steps(signed_in):
    assert "Añade tu primer vehículo" in signed_in.get("/").text
    assert signed_in.get("/apuntar").request.path == "/vehiculos/nuevo"
    assert "Todavía no has añadido ninguno" in signed_in.get("/vehiculos").text
    assert "Todavía no hay ninguno" in signed_in.get("/gastos").text
    assert "apunta dos depósitos llenos" in signed_in.get("/estadisticas").text


def test_a_vehicle_with_all_its_data(signed_in, garage, admin):
    data = {
        **CAR,
        "plate": "0000 bbb",
        "km": "212.000",
        "inspection_due": ago(-1),
        "insurance_due": ago(1),
        "insurer": "Seguros de ejemplo",
        "policy": "EJ-1",
        "notes": "Uno\r\ndos",
        "part": ["Aceite", "", "Bujía"],
        "detail": ["5W-30", "", ""],
    }
    page = signed_in.send("/vehiculos/nuevo", **data).text
    for shown in ("0000 BBB", "212.000", "falta 1 día", "venció hace 1 día", "Póliza EJ-1", "5W-30", "Uno\ndos"):
        assert shown in page
    saved = garage.vehicles(admin)[0]
    assert saved["parts"] == [["Aceite", "5W-30"], ["Bujía", ""]]
    form = signed_in.get(f"/vehiculos/{saved['id']}/cambiar").text
    assert 'value="212.000"' in form
    assert 'value="5W-30"' in form


def test_change_a_vehicle(signed_in, garage, admin, car):
    path = f"/vehiculos/{car}/cambiar"
    assert "Cambios guardados." in signed_in.send(path, **{**CAR, "name": "Golf"}).text
    assert [vehicle["name"] for vehicle in garage.vehicles(admin)] == ["Golf"]
    answer = signed_in.send(path, **{**CAR, "name": ""})
    assert answer.status_code == 422
    assert garage.vehicles(admin)[0]["name"] == "Golf"


@pytest.mark.parametrize(
    ("wrong", "problem"),
    [
        ({"name": " "}, "Nombre: escribe cómo llamas"),
        ({"name": "x" * 31}, "Nombre: escribe 30 caracteres"),
        ({"icon": "nave"}, "Tipo: elige una opción"),
        ({"color": ""}, "Color: elige una opción"),
        ({"fuel": "Agua"}, "Combustible: elige una opción"),
        ({"km": "muchos"}, "Kilómetros: escribe un número sin decimales ni letras, 9.999.999 como mucho."),
        ({"km": "10000000"}, "Kilómetros: escribe un número"),
        ({"insurance_due": "mañana"}, "Seguro: elige una fecha"),
        ({"inspection_due": "2100-01-01"}, "ITV: elige una fecha"),
        ({"inspection_due": "1949-12-31"}, "ITV: elige una fecha"),
        ({"part": "", "detail": "5W-30"}, "Ficha: pon nombre"),
        ({"part": ["x"] * 41, "detail": ["y"] * 41}, "Ficha: apunta 40 datos"),
        ({"notes": "x" * 2001}, "Notas: escribe 2000 caracteres"),
    ],
)
def test_a_vehicle_with_a_mistake(signed_in, garage, admin, wrong, problem):
    answer = signed_in.send("/vehiculos/nuevo", **{**CAR, **wrong})
    assert answer.status_code == 422
    assert problem in answer.text
    assert garage.vehicles(admin) == []


def test_delete_a_vehicle_and_its_expenses(signed_in, garage, admin, car, add):
    add()
    form = f"/vehiculos/{car}/cambiar"
    assert "todos sus gastos (1)" in signed_in.get(form).text
    assert "Vehículo borrado." in signed_in.send(f"/vehiculos/{car}/borrar", page=form).text
    assert garage.vehicles(admin) == []
    assert garage.expenses(admin) == []


def test_add_a_refuelling(signed_in, garage, admin, car, add):
    assert "Passat" in signed_in.get("/apuntar").text
    assert "Repostaje" in signed_in.get(f"/apuntar/{car}").text
    page = add(amount="74,74", units="52,30", price="1,429", km="213.716", is_full="on", place="Estación <1>").text
    assert "Gasto guardado." in page
    assert "74,74\N{NO-BREAK SPACE}€" in page
    saved = dict(garage.expenses(admin)[0])
    assert (saved["cents"], saved["hundredths"], saved["price"], saved["km"]) == (7474, 5230, 1429, 213716)
    assert saved["is_full"]
    form = signed_in.get(f"/gastos/{saved['id']}").text
    for shown in ('value="74,74"', 'value="52,30"', 'value="1,429"', 'value="213.716"', "Estación &lt;1&gt;"):
        assert shown in form
    assert "213.716" in signed_in.get(f"/vehiculos/{car}").text


@pytest.mark.parametrize("kind", forms.KINDS)
def test_every_kind_can_be_saved_and_changed(signed_in, garage, admin, add, kind):
    assert "Gasto guardado." in add(kind).text
    saved = garage.expenses(admin)[0]
    assert saved["kind"] == kind
    answer = signed_in.send(f"/gastos/{saved['id']}", day=ago(3), amount="20,5")
    assert "Cambios guardados." in answer.text
    changed = garage.expenses(admin)[0]
    assert (changed["kind"], changed["day"], changed["cents"]) == (kind, ago(3), 2050)


@pytest.mark.parametrize(
    ("kind", "wrong", "problem"),
    [
        ("peaje", {"amount": ""}, "Importe: escribe cuánto has pagado."),
        ("peaje", {"amount": "0"}, "Importe: escribe cuánto has pagado."),
        ("peaje", {"amount": "diez"}, "Importe: escribe un número con 2 decimales como mucho y sin letras"),
        ("peaje", {"amount": "1000000,01"}, "Importe: escribe un número"),
        ("peaje", {"day": ""}, "Fecha: elige hoy o un día anterior."),
        ("peaje", {"day": ago(-1)}, "Fecha: elige hoy o un día anterior."),
        ("peaje", {"place": "x" * 81}, "Sitio: escribe 80 caracteres"),
        ("repostaje", {"units": "x"}, "Cantidad: escribe un número"),
        ("repostaje", {"price": "1,4299"}, "Precio: escribe un número con 3 decimales"),
        ("itv", {"due": "nunca"}, "Vence el: elige una fecha"),
        ("peaje", {"form_id": "x" * 81}, "Formulario: escribe 80 caracteres"),
    ],
)
def test_an_expense_with_a_mistake(garage, admin, add, kind, wrong, problem):
    answer = add(kind, **wrong)
    assert answer.status_code == 422
    assert problem in answer.text
    assert garage.expenses(admin) == []


def test_work_without_cost(garage, admin, add):
    assert "Sin coste" in add("neumaticos", amount="", work="Cambio de ruedas", km="212.000").text
    assert garage.expenses(admin)[0]["work"] == "Cambio de ruedas"


def test_the_same_form_twice_saves_one_expense(garage, admin, add):
    add("peaje", form_id="same")
    assert "Gasto guardado." in add("peaje", form_id="same").text
    assert len(garage.expenses(admin)) == 1


def test_numbers_that_do_not_fit_can_be_confirmed(garage, admin, add):
    fields = {"amount": "80", "units": "52,30", "price": "1,429"}
    answer = add(**fields)
    assert answer.status_code == 422
    doubt = re.search(r'name="confirmed" value="([^"]+)"', answer.text)[1]
    assert "salen 74,74" in doubt
    assert add(**{**fields, "amount": "90"}, confirmed=doubt).status_code == 422
    assert garage.expenses(admin) == []
    assert "Gasto guardado." in add(**fields, confirmed=doubt).text


@pytest.mark.parametrize(("amount", "status"), [("74,76", 200), ("74,77", 422), ("74,72", 200), ("74,71", 422)])
def test_the_pump_may_round(add, amount, status):
    assert add(amount=amount, units="52,30", price="1,429").status_code == status


@pytest.mark.parametrize(
    ("days", "km", "problem"),
    [
        (0, "999", "Ya hay un gasto anterior con más kilómetros."),
        (0, "1.000", None),
        (20, "1.001", "Ya hay un gasto posterior con menos kilómetros."),
        (20, "1.000", None),
        (10, "5", None),
    ],
)
def test_kilometers_out_of_order(add, days, km, problem):
    add("peaje", day=ago(10), km="1.000")
    add("peaje", day=ago(10))
    answer = add("peaje", day=ago(days), km=km)
    assert answer.status_code == (422 if problem else 200)
    assert problem is None or problem in answer.text


def test_an_expense_does_not_doubt_of_itself(signed_in, garage, admin, add):
    add("peaje", day=ago(10), km="1.000")
    saved = garage.expenses(admin)[0]
    answer = signed_in.send(f"/gastos/{saved['id']}", day=ago(5), amount="10", km="900")
    assert "Cambios guardados." in answer.text
    assert signed_in.send(f"/gastos/{saved['id']}", day=ago(5), amount="").status_code == 422


@pytest.mark.parametrize(
    ("kind", "first", "second", "useful"),
    [
        (
            "repostaje",
            {"km": "1.000", "units": "7", "is_full": "on"},
            {"km": "2.000", "units": "56", "is_full": "on"},
            "Has gastado 5,6 litros cada 100 km.",
        ),
        ("repostaje", {"km": "1.000", "is_full": "on"}, {"km": "2.000", "units": "56"}, None),
        ("neumaticos", {"km": "1.000"}, {"km": "41.500"}, "El anterior fue hace 40.500 km."),
        ("neumaticos", {"km": "1.000"}, {}, None),
        ("neumaticos", {"work": "Pinchazo", "km": "1.000"}, {"work": "Cambio de ruedas", "km": "2.000"}, None),
        ("seguro", {"amount": "389"}, {"amount": "402,15"}, "Son 13,15\N{NO-BREAK SPACE}€ más que el recibo anterior."),
        ("seguro", {"amount": "389"}, {"amount": "380"}, "Son 9,00\N{NO-BREAK SPACE}€ menos que el recibo anterior."),
        ("seguro", {"amount": "389"}, {"amount": "389"}, None),
        ("seguro", {"amount": "389"}, {"amount": "300", "day": ago(30)}, None),
        ("peaje", {}, {"amount": "20"}, None),
    ],
)
def test_something_useful_after_saving(add, kind, first, second, useful):
    add(kind, **{"day": ago(20), **first})
    notice = re.search(r'class="notice">([^<]+)<', add(kind, **second).text)[1]
    assert notice == " ".join(filter(None, ["Gasto guardado.", useful]))


@pytest.mark.parametrize(("kind", "field"), [("seguro", "insurance_due"), ("itv", "inspection_due")])
def test_the_new_date_goes_to_the_vehicle(signed_in, garage, admin, add, kind, field):
    add(kind, due=ago(-300))
    assert garage.vehicles(admin)[0][field] == ago(-300)
    add(kind, due=ago(-100))
    assert garage.vehicles(admin)[0][field] == ago(-300)
    signed_in.send(f"/gastos/{garage.expenses(admin)[0]['id']}", day=ago(0), amount="10", due=ago(-400))
    assert garage.vehicles(admin)[0][field] == ago(-400)


@pytest.mark.parametrize(
    ("left", "words", "is_urgent"),
    [
        (-2, "hace 2 días", True),
        (0, "vence hoy", True),
        (29, "faltan 29 días", True),
        (30, "faltan 30 días", False),
    ],
)
def test_what_is_coming(signed_in, garage, admin, car, left, words, is_urgent):
    garage.set_due(admin, car, "seguro", ago(-left))
    page = signed_in.get("/vehiculos").text
    assert words in page
    assert ('class="urgent"' in page) is is_urgent
    assert "Lo próximo" in signed_in.get("/").text


def test_find_expenses(signed_in, car, add):
    add("peaje", place="Autopista Ñ", day=ago(40))
    add("parking", place="Centro")
    everything = signed_in.get("/gastos").text
    assert "2 gastos" in everything
    assert "Marzo 2027" in everything
    assert "Febrero 2027" in everything
    assert "1 gasto<" in signed_in.get("/gastos?q=autopista ñ").text
    assert "2 gastos" in signed_in.get(f"/gastos?q=passat&vehiculo={car}").text
    assert "No hay gastos que coincidan" in signed_in.get("/gastos?q=nada").text
    # A vehicle that is not there any more does not leave the page empty.
    assert "2 gastos" in signed_in.get("/gastos?vehiculo=99").text


def test_switch_the_vehicles_on_and_off(signed_in, garage, admin, add):
    assert 'role="switch"' not in signed_in.get("/gastos").text
    for name in ("Moto", "Scooter"):
        signed_in.send("/vehiculos/nuevo", **{**CAR, "name": name})
    add("peaje")
    car, moto, scooter = (v["id"] for v in garage.vehicles(admin))
    everything = signed_in.get("/gastos").text
    assert everything.count('aria-checked="true"') == 3
    assert f'href="/gastos?vehiculo={moto}&amp;vehiculo={scooter}"' in everything
    some = signed_in.get(f"/gastos?vehiculo={moto}&vehiculo={scooter}").text
    assert "Solo Moto, Scooter" in some
    assert "No hay gastos que coincidan" in some
    assert f'name="vehiculo" value="{scooter}"' in some
    assert some.count('href="/gastos" role="switch"') == 1
    assert signed_in.get(f"/gastos?vehiculo={car}").text.count('href="/gastos" role="switch"') == 1
    assert f"vehiculo={moto}" in signed_in.get(f"/estadisticas?ver=seguro&vehiculo={moto}").text


def test_statistics(signed_in, garage, admin, add):
    signed_in.send("/vehiculos/nuevo", **{**CAR, "name": "Moto", "icon": "viaje"})
    moto = garage.vehicles(admin)[1]["id"]
    add(day=ago(20), amount="70", units="50", km="1.000", is_full="on")
    add(amount="84", units="60", km="2.000", is_full="on")
    add("reparacion", amount="142", work="Batería")
    add("seguro", amount="389", day=ago(364))
    add("seguro", amount="371", day=ago(365))
    fuel = signed_in.get("/estadisticas").text
    assert ">6,0<" in fuel
    assert ">1,400<" in fuel
    work = signed_in.get("/estadisticas?ver=mantenimiento").text
    assert "142,00\N{NO-BREAK SPACE}€" in work
    assert "Por vehículo" in work
    assert "Batería" not in signed_in.get(f"/estadisticas?ver=mantenimiento&vehiculo={moto}").text
    assert ">389,00\N{NO-BREAK SPACE}€</strong>" in signed_in.get("/estadisticas?ver=seguro").text


def test_the_start_compares_with_last_month(signed_in, add):
    add("peaje", amount="50", day="2027-02-20")
    add("peaje", amount="20")
    page = signed_in.get("/").text
    assert "30\N{NO-BREAK SPACE}€ menos" in page
    assert "que en febrero a estas alturas" in page


def test_delete_an_expense(signed_in, garage, admin, add):
    add()
    path = f"/gastos/{garage.expenses(admin)[0]['id']}"
    assert "Gasto borrado." in signed_in.send(f"{path}/borrar", page=path).text
    assert garage.expenses(admin) == []


def test_nobody_reaches_what_is_not_theirs(stranger, garage, admin, car, add):
    add("peaje", place="Secreto")
    expense = garage.expenses(admin)[0]["id"]
    for path in (f"/vehiculos/{car}", f"/vehiculos/{car}/cambiar", f"/apuntar/{car}", f"/gastos/{expense}"):
        assert stranger.get(path).status_code == 404
    for path in (
        f"/vehiculos/{car}/cambiar",
        f"/vehiculos/{car}/borrar",
        f"/apuntar/{car}/peaje",
        f"/gastos/{expense}",
        f"/gastos/{expense}/borrar",
    ):
        fields = {**CAR, "day": ago(0), "amount": "1", "form_id": "x"}
        assert stranger.send(path, page="/", **fields).status_code == 404
    for path in ("/", "/gastos", f"/gastos?vehiculo={car}", "/estadisticas", "/vehiculos"):
        page = stranger.get(path).text
        assert "Secreto" not in page
        assert "Passat" not in page
    assert garage.expenses(admin)[0]["place"] == "Secreto"


def test_the_data_checks_the_owner_too(garage, store, admin, car, add):
    """The pages already refuse it, so this would only matter if one of them forgot."""
    add("peaje", place="Mío")
    luis = store.register(store.invite(), "luis", "hash")
    vehicle, expense = garage.vehicles(admin)[0], dict(garage.expenses(admin)[0])
    garage.save_vehicle(luis, {**vehicle, "name": "Robado"}, car)
    garage.set_due(luis, car, "itv", ago(0))
    garage.add_expense(luis, car, "other", expense)
    garage.change_expense(luis, expense["id"], {**expense, "place": "Suyo"})
    garage.delete_expense(luis, expense["id"])
    garage.delete_vehicle(luis, car)
    assert garage.vehicles(admin) == [vehicle]
    assert [dict(e) for e in garage.expenses(admin)] == [expense]


def test_an_unknown_kind_does_not_exist(signed_in, car):
    assert signed_in.get(f"/apuntar/{car}/nave").status_code == 404


def test_every_vehicle_has_its_drawing():
    assert {*VEHICLES, *forms.KINDS} <= set(ART)
    for name in ART:
        assert len({len(row) for row in ART[name].split()}) == 1, name
    for color, (_, value) in COLORS.items():
        assert value in icon("berlina", color)


def test_electric_charges_of_older_versions_are_kept(signed_in, garage, admin, add, store):
    add("peaje")
    with store.connect() as db:
        db.execute("UPDATE expenses SET kind = 'recarga'")
    Garage(store)
    assert [e["kind"] for e in garage.expenses(admin)] == ["otro"]
    assert signed_in.get("/gastos").status_code == 200
