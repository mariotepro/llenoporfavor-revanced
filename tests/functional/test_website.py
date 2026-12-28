"""Use cases in a browser, with the whole app running."""

import base64
import http.client
import os
import re
import socket
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from conftest import Claude
from playwright.sync_api import expect, sync_playwright

import figures
import web

ROOT = Path(__file__).parents[2]
START_SECONDS = 10
# In another time zone, the receipts of today would be from tomorrow for an hour or two.
PHONE = {"viewport": {"width": 320, "height": 640}, "timezone_id": str(figures.ZONE)}
LAUNCH = "import sys, web; web.PORT = int(sys.argv[1]); web.main()"


def wait_until_open(port):
    """Wait until the app accepts connections."""
    deadline = time.monotonic() + START_SECONDS
    while time.monotonic() < deadline:
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", port)) == 0:
                return
        time.sleep(0.05)
    pytest.fail("The app has not started")


@pytest.fixture
def claude():
    """Claude that never leaves this computer."""
    fake = Claude()
    fake.said["day"] = figures.today().isoformat()
    yield fake
    fake.server.shutdown()
    fake.server.server_close()


@pytest.fixture
def settings(tmp_path, claude):
    """Settings of an app with its own database."""
    return {
        **os.environ,
        "LLENO_DB": str(tmp_path / "lleno.db"),
        "LLENO_KEY": "only for the tests",
        "ANTHROPIC_API_KEY": "fake key",
        "ANTHROPIC_BASE_URL": claude.address,
    }


@pytest.fixture
def address(settings):
    """Start the app in a free port."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    process = subprocess.Popen([sys.executable, "-c", LAUNCH, str(port)], cwd=ROOT, env=settings)
    try:
        wait_until_open(port)
        yield f"http://127.0.0.1:{port}"
    finally:
        process.terminate()
        process.wait(timeout=START_SECONDS)


@pytest.fixture(scope="module")
def browser():
    """Browser whose windows do not share anything."""
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        yield browser
        browser.close()


def is_problem(message):
    """Tell if the browser complains. The app asks who is using it, and the answer to a visitor is a 401."""
    return message.type == "error" and not message.location["url"].endswith("/sesion")


@pytest.fixture
def new_phone(browser, address):
    """Phones that fail the test if they block or miss something."""
    problems, contexts = [], []

    def create():
        contexts.append(browser.new_context(**PHONE, base_url=address))
        page = contexts[-1].new_page()
        page.on("console", lambda message: is_problem(message) and problems.append(message.text))
        page.on("pageerror", lambda error: problems.append(str(error)))
        # Leaving a page stops what it was still loading, which is not a problem.
        page.on("requestfailed", lambda request: "ABORTED" in request.failure or problems.append(request.url))
        return page

    yield create
    for context in contexts:
        context.close()
    assert problems == []


@pytest.fixture
def temporary_password(settings):
    """Return the password that the server gives to the admin."""
    command = [sys.executable, "passwords.py", "ana"]
    output = subprocess.run(command, cwd=ROOT, env=settings, capture_output=True, text=True, check=True).stdout
    return re.search("temporal: (.+)", output)[1]


def sign_in(page, name, password):
    """Fill in the form as a person would."""
    page.goto("/")
    page.get_by_label("Nombre de usuario").fill(name)
    page.get_by_label("Contraseña").fill(password)
    page.get_by_role("button", name="Entrar").click()


def test_a_visitor_sees_the_form(new_phone):
    page = new_phone()
    page.goto("/")
    expect(page.get_by_role("heading", name="Entrar")).to_be_visible()
    assert page.evaluate("document.querySelector('img').naturalWidth") > 0
    assert page.evaluate("getComputedStyle(document.body).backgroundColor") == "rgb(0, 0, 0)"
    assert page.evaluate("document.documentElement.scrollWidth") == 320


def test_from_the_first_password_to_inviting_someone(new_phone, temporary_password):
    phone = new_phone()
    sign_in(phone, "ana", temporary_password)
    phone.get_by_label("Contraseña actual").fill(temporary_password)
    phone.get_by_label("Contraseña nueva").fill("caballo lento sin prisa")
    phone.get_by_role("button", name="Cambiar contraseña").click()
    expect(phone.get_by_role("heading", name="Hola, ana")).to_be_visible()
    phone.get_by_role("button", name="Tu cuenta").click()
    phone.get_by_role("button", name="Crear una invitación").click()
    code = phone.locator(".code").inner_text()

    guest = new_phone()
    guest.goto("/")
    guest.get_by_role("link", name="Tengo una invitación").click()
    guest.get_by_label("Código de la invitación").fill(code)
    guest.get_by_label("Nombre de usuario").fill("Luis")
    guest.get_by_label("Contraseña nueva").fill("cuatro nubes de verano")
    guest.get_by_role("button", name="Crear cuenta").click()
    expect(guest.get_by_role("heading", name="Hola, luis")).to_be_visible()
    guest.get_by_role("button", name="Tu cuenta").click()
    guest.get_by_role("button", name="Salir").click()
    expect(guest.get_by_role("heading", name="Entrar")).to_be_visible()
    sign_in(guest, "luis", "cuatro nubes de verano")
    expect(guest.get_by_role("heading", name="Hola, luis")).to_be_visible()


@pytest.fixture
def phone(new_phone, temporary_password):
    """Phone where Ana has signed in, with a vehicle."""
    page = new_phone()
    sign_in(page, "ana", temporary_password)
    page.get_by_label("Contraseña actual").fill(temporary_password)
    page.get_by_label("Contraseña nueva").fill("caballo lento sin prisa")
    page.get_by_role("button", name="Cambiar contraseña").click()
    expect(page.get_by_role("heading", name="Lleno, por favor")).to_be_visible()
    page.goto("/vehiculos/nuevo")
    page.get_by_label("Nombre").fill("Passat")
    expect(page.get_by_role("radio", name="Berlina")).to_be_hidden()
    page.locator(".drawing summary").click()
    page.get_by_role("radio", name="Berlina").check()
    expect(page.get_by_role("radio", name="Berlina")).to_be_hidden()
    expect(page.locator(".drawing summary")).to_contain_text("Berlina")
    page.get_by_role("button", name="Guardar vehículo").click()
    expect(page.get_by_role("heading", name="Passat")).to_be_visible()
    return page


def test_add_an_expense_and_find_it(phone):
    phone.goto("/")
    phone.get_by_role("link", name="Apuntar un gasto").click()
    phone.get_by_role("link", name="Passat").first.click()
    phone.get_by_role("link", name="Repostaje").click()
    phone.get_by_label("Importe en €").fill("74,74")
    phone.get_by_label("Litros").fill("52,30")
    expect(phone.get_by_text("Sale a 1,429 € el litro.")).to_be_visible()
    phone.get_by_label("Kilómetros").fill("213.716")
    phone.get_by_role("button", name="Guardar gasto").click()
    expect(phone.get_by_role("status")).to_contain_text("Gasto guardado.")
    expect(phone.get_by_role("link", name="Repostaje")).to_contain_text("213.716 km")


def test_nothing_is_wider_than_the_phone(phone):
    for path in ("/", "/gastos", "/estadisticas", "/vehiculos", "/vehiculos/nuevo"):
        phone.goto(path)
        assert phone.evaluate("document.documentElement.scrollWidth") == 320, path


def test_the_account_menu_changes_the_password(phone):
    phone.goto("/")
    menu = phone.locator("#account")
    expect(menu).to_be_hidden()
    phone.get_by_role("button", name="Tu cuenta").click()
    expect(menu).to_be_visible()
    phone.mouse.click(5, 700)
    expect(menu).to_be_hidden()
    phone.get_by_role("button", name="Tu cuenta").click()
    phone.get_by_role("link", name="Cambiar contraseña").click()
    expect(phone.get_by_label("Contraseña actual")).to_be_visible()


def test_the_version_is_seen_without_coverage(traveler):
    set_offline(traveler, True)
    traveler.goto("/")
    traveler.get_by_role("button", name="Tu cuenta").click()
    traveler.get_by_role("link", name="Acerca de").click()
    expect(traveler.get_by_role("heading", name="Acerca de")).to_be_visible()
    expect(traveler.get_by_text(f"Versión {web.VERSION}")).to_be_visible()
    traveler.reload()
    expect(traveler.get_by_text(f"Versión {web.VERSION}")).to_be_visible()


def save_window(page):
    """Save what is written in the small window, and wait until it goes away."""
    page.get_by_role("dialog").get_by_role("button", name="Guardar", exact=True).click()
    expect(page.get_by_role("dialog")).to_have_count(0)


def add_part(page, name, detail):
    """Add something to the technical sheet of a vehicle."""
    page.get_by_role("button", name="Añadir dato").click()
    page.get_by_label("Qué es").fill(name)
    page.get_by_label("Cuál lleva").fill(detail)
    save_window(page)


def test_a_vehicle_is_changed_without_leaving_it(phone):
    phone.goto("/vehiculos")
    phone.get_by_role("link", name="Passat").click()
    phone.get_by_role("button", name="Seguro").click()
    soon = figures.today() + timedelta(days=12)
    phone.get_by_label("Vence el").fill(soon.isoformat())
    phone.get_by_label("Aseguradora").fill("Ejemplo")
    phone.get_by_label("Póliza").fill("A-1")
    save_window(phone)
    expect(phone.get_by_role("button", name="Seguro")).to_contain_text(re.compile("12.*días.*Ejemplo.*Póliza A-1"))
    expect(phone.get_by_role("button", name="Seguro")).to_contain_text("Vence pronto")
    for days, text in ((1, "día"), (0, "vence hoy"), (-2, re.compile("venció hace 2 días.*Vencido"))):
        phone.get_by_role("button", name="ITV").click()
        phone.get_by_label("Vence el").fill((figures.today() + timedelta(days=days)).isoformat())
        save_window(phone)
        expect(phone.get_by_role("button", name="ITV")).to_contain_text(text)
    add_part(phone, "Bombillas", "H4")
    phone.get_by_role("button", name="Bombillas").click()
    phone.get_by_label("Cuál lleva").fill("H7")
    save_window(phone)
    expect(phone.get_by_role("button", name="Bombillas")).to_contain_text("H7")
    phone.get_by_role("button", name="Bombillas").click()
    phone.get_by_role("button", name="Borrar dato").click()
    expect(phone.get_by_role("status")).to_contain_text("Dato borrado.")
    expect(phone.get_by_role("button", name="Bombillas")).to_have_count(0)
    phone.reload()
    expect(phone.get_by_role("button", name="Seguro")).to_contain_text("Ejemplo")


def test_a_window_closed_changes_nothing(phone):
    phone.goto("/vehiculos")
    phone.get_by_role("link", name="Passat").click()
    phone.get_by_role("button", name="Escribir nota").click()
    phone.get_by_role("textbox", name="Notas").fill("Nada")
    swipe(phone, 50, 250)
    phone.get_by_role("button", name="Cerrar sin guardar").click()
    expect(phone.get_by_role("dialog")).to_have_count(0)
    expect(phone.get_by_role("button", name="Escribir nota")).to_be_visible()
    phone.get_by_role("button", name="Añadir dato").click()
    phone.get_by_label("Qué es").fill("  ")
    phone.get_by_role("dialog").get_by_role("button", name="Guardar", exact=True).click()
    expect(phone.get_by_role("alert")).to_contain_text("Escribe el nombre del dato")
    phone.go_back()
    expect(phone.get_by_role("dialog")).to_have_count(0)


def test_the_data_of_a_vehicle_do_not_touch_the_rest(phone):
    phone.goto("/vehiculos")
    phone.get_by_role("link", name="Passat").click()
    add_part(phone, "Aceite", "5W-30")
    phone.get_by_role("link", name="Apuntar gasto").click()
    phone.get_by_role("link", name="Mantenimiento").click()
    phone.get_by_label("Kilómetros").fill("94.500")
    phone.get_by_role("button", name="Guardar gasto").click()
    expect(phone.get_by_role("status")).to_contain_text("Gasto guardado.")
    phone.goto("/vehiculos")
    phone.get_by_role("link", name="Passat").click()
    phone.get_by_role("link", name="Cambiar los datos").click()
    expect(phone.get_by_label("Kilómetros")).to_have_value("94.500")
    phone.get_by_role("radio", name="Azul").check()
    phone.get_by_role("radio", name="Diésel").check()
    band = phone.locator("label .band")
    phone.get_by_label("Matrícula").fill("M-0000-ZZ")
    expect(band).to_be_hidden()
    phone.get_by_label("Matrícula").fill("0000 bbb")
    expect(band).to_be_visible()
    phone.get_by_role("button", name="Guardar vehículo").click()
    expect(phone.get_by_role("button", name="Aceite")).to_contain_text("5W-30")
    expect(phone.locator(".vehicle.main")).to_contain_text(re.compile("94.500.*km.*0000 BBB.*Diésel"))
    # The kilometers of an expense go away with it.
    phone.goto("/gastos")
    phone.get_by_role("link", name="Mantenimiento").click()
    phone.get_by_text("Borrar gasto").first.click()
    phone.get_by_role("button", name="Sí, borrar").click()
    expect(phone.get_by_role("status")).to_contain_text("Gasto borrado.")
    phone.goto("/vehiculos")
    expect(phone.get_by_role("link", name="Passat")).not_to_contain_text("94.500")


def test_the_day_of_an_expense_takes_one_tap(phone):
    phone.goto("/")
    phone.get_by_role("link", name="Apuntar un gasto").click()
    phone.get_by_role("link", name="Passat").click()
    phone.get_by_role("link", name="Otro").click()
    today, day = figures.today(), phone.get_by_label("Fecha")
    expect(phone.get_by_role("button", name="Hoy", pressed=True)).to_be_visible()
    phone.get_by_role("button", name="Ayer").click()
    expect(day).to_have_value((today - timedelta(days=1)).isoformat())
    expect(phone.get_by_role("button", name="Ayer", pressed=True)).to_be_visible()
    day.fill("2020-05-04")
    expect(phone.get_by_text("Lunes, 4 de mayo de 2020")).to_be_visible()
    expect(phone.get_by_role("button", pressed=True)).to_have_count(0)
    phone.get_by_role("button", name="Hoy").click()
    expect(day).to_have_value(today.isoformat())
    phone.get_by_label("Importe en €").fill("123.456,78")
    assert phone.evaluate("document.documentElement.scrollWidth") == 320
    amount, symbol = (phone.locator(f".amount .written {tag}").bounding_box() for tag in ("input", "b"))
    assert symbol["x"] >= amount["x"] + amount["width"]
    assert symbol["y"] < amount["y"] + amount["height"]


def test_another_expense_says_what_it_is(phone):
    phone.goto("/")
    phone.get_by_role("link", name="Apuntar un gasto").click()
    phone.get_by_role("link", name="Passat").click()
    phone.get_by_role("link", name="Otro").click()
    phone.get_by_label("Importe en €").fill("20")
    phone.get_by_label("Qué es").fill("  ")
    phone.get_by_role("button", name="Guardar gasto").click()
    expect(phone.get_by_role("alert")).to_contain_text("Escribe qué has pagado")
    phone.get_by_label("Qué es").fill("Informe del vehículo")
    phone.get_by_role("button", name="Guardar gasto").click()
    expect(phone.get_by_role("link", name="Informe del vehículo")).to_contain_text("20,00")


def test_long_details_do_not_cover_their_names(phone):
    phone.goto("/vehiculos")
    phone.get_by_role("link", name="Passat").first.click()
    add_part(phone, "Neumáticos", "215/60 R16 o 215/55 R17 de serie; mira el flanco (por comprobar)")
    add_part(phone, "n" * 80, "v" * 80)
    # All at once, because the screen is drawn again when the server answers.
    gaps = phone.locator(".fact:has(small)").evaluate_all(
        """(facts) => facts.map((fact) => {
            const [name, detail] = ["small", "b"].map((tag) => fact.querySelector(tag).getBoundingClientRect());
            return detail.top - name.bottom;
        })"""
    )
    assert len(gaps) == 2
    assert min(gaps) >= 0
    assert phone.evaluate("document.documentElement.scrollWidth") == 320


def test_choosing_a_vehicle_takes_one_tap(phone):
    for _ in range(5):
        phone.goto("/vehiculos/nuevo")
        phone.get_by_label("Nombre").fill("Moto de carretera larga")
        phone.get_by_role("button", name="Guardar vehículo").click()
        expect(phone.get_by_role("status")).to_contain_text("Vehículo guardado.")
    for path in ("/gastos", "/estadisticas"):
        phone.goto(path)
        expect(phone.locator(".filter a")).to_have_count(6)
        # All at once, because the screen is drawn again when the server answers.
        sides = phone.locator(".filter a").evaluate_all(
            "(all) => all.map((one) => one.getBoundingClientRect()).flatMap(({ left, right }) => [left, right])"
        )
        assert min(sides) >= 0, path
        assert max(sides) <= 320, path
        passat = phone.get_by_role("switch", name="Passat")
        expect(passat).to_be_checked()
        passat.click()
        expect(passat).not_to_be_checked()
        expect(phone.get_by_role("switch", checked=True)).to_have_count(5)
        passat.click()
        expect(phone.get_by_role("switch", checked=True)).to_have_count(6)
        assert phone.evaluate("document.documentElement.scrollWidth") == 320


def swipe(page, start, end):
    """Move a finger sideways."""
    page.evaluate(
        """([start, end]) => {
            const target = document.querySelector("dialog") ?? document.querySelector("main");
            const at = (x) => [new Touch({identifier: 1, target, clientX: x, clientY: 300})];
            const options = {bubbles: true};
            target.dispatchEvent(new TouchEvent("touchstart", {...options, touches: at(start)}));
            target.dispatchEvent(new TouchEvent("touchend", {...options, changedTouches: at(end)}));
        }""",
        [start, end],
    )


def test_swipe_between_sections_and_back(phone):
    phone.goto("/")
    expect(phone.get_by_role("navigation")).to_be_visible()
    swipe(phone, 50, 250)
    swipe(phone, 250, 200)
    expect(phone).to_have_url(re.compile("/$"))
    swipe(phone, 250, 50)
    expect(phone.get_by_role("heading", name="Gastos", exact=True)).to_be_visible()
    swipe(phone, 50, 250)
    expect(phone).to_have_url(re.compile("/$"))
    phone.goto("/vehiculos/nuevo")
    expect(phone.get_by_label("Nombre")).to_be_visible()
    swipe(phone, 50, 250)
    expect(phone).to_have_url(re.compile("/vehiculos$"))


def test_a_swipe_does_not_lose_what_was_written(phone):
    phone.goto("/vehiculos/nuevo")
    phone.get_by_label("Nombre").fill("Moto")
    swipe(phone, 50, 250)
    phone.wait_for_timeout(300)
    expect(phone).to_have_url(re.compile("/vehiculos/nuevo$"))


@pytest.fixture
def photo(browser):
    """Big photo, like those of a phone."""
    page = browser.new_page()
    encoded = page.evaluate(
        """() => {
            const canvas = Object.assign(document.createElement("canvas"), {width: 4000, height: 3000});
            canvas.getContext("2d").fillRect(0, 0, 2000, 3000);
            return canvas.toDataURL("image/png").split(",")[1];
        }"""
    )
    page.close()
    return {"name": "foto.png", "mimeType": "image/png", "buffer": base64.b64decode(encoded)}


READ = re.compile("^Leer (la foto|las . fotos)$")


def open_photos(phone):
    """Go to the page where the photos are chosen."""
    phone.goto("/")
    phone.get_by_role("link", name="Apuntar un gasto").click()
    phone.get_by_role("link", name="Passat").first.click()


def test_read_the_pump_and_the_odometer(phone, photo, claude):
    claude.said["km"] = ""
    open_photos(phone)
    phone.get_by_label("Abrir galería").set_input_files([photo, photo])
    expect(phone.get_by_role("heading", name="Fotos del gasto")).to_be_visible()
    camera = phone.get_by_label("Hacer foto")
    expect(camera).to_have_attribute("capture", "environment")
    camera.set_input_files(photo)
    phone.get_by_role("button", name="Quitar foto 3").click()
    expect(phone.get_by_role("button", name="Quitar foto")).to_have_count(2)
    phone.get_by_role("button", name=READ).click()
    expect(phone.get_by_role("heading", name="¿Está bien?")).to_be_visible()
    assert len(claude.asked[0]["messages"][0]["content"]) == 3
    expect(phone.get_by_text("74,74")).to_be_visible()
    phone.get_by_role("button", name="Ampliar foto 1").click()
    assert phone.evaluate("document.querySelector('.photos .large img').naturalWidth") == 1800
    assert phone.evaluate("document.documentElement.scrollWidth") == 320
    phone.get_by_label("Kilómetros").fill("213.716")
    phone.get_by_role("button", name="Guardar gasto").click()
    expect(phone.get_by_role("status")).to_contain_text("Gasto guardado.")
    expect(phone).to_have_url(re.compile("/gastos$"))
    expect(phone.get_by_role("link", name="Repostaje")).to_contain_text("213.716 km")
    phone.goto("/")
    expect(phone.get_by_role("heading", name="Últimos gastos")).to_be_visible()
    expect(phone.get_by_role("heading", name="Pendiente")).to_be_hidden()


def test_the_wrong_kind_is_changed_before_saving(phone, photo):
    open_photos(phone)
    phone.get_by_label("Abrir galería").set_input_files(photo)
    phone.get_by_role("button", name=READ).click()
    phone.get_by_text("Cambiar algo").click()
    phone.get_by_label("Tipo de gasto").select_option("Mantenimiento")
    phone.get_by_label("Qué se ha hecho").fill("Aceite y filtros")
    phone.get_by_role("button", name="Guardar gasto").click()
    expect(phone.get_by_role("link", name="Aceite y filtros")).to_contain_text("74,74")


def test_the_date_of_an_invoice_is_checked_when_it_is_not_read(phone, photo, claude):
    claude.said.update(kind="mantenimiento", day="", work="Aceite y filtros", units="", price="")
    open_photos(phone)
    phone.get_by_label("Abrir galería").set_input_files(photo)
    phone.get_by_role("button", name=READ).click()
    expect(phone.get_by_role("heading", name="Revisa esto")).to_be_visible()
    expect(phone.get_by_label("Fecha")).to_be_visible()
    expect(phone.get_by_label("Fecha")).to_have_value(figures.today().isoformat())
    expect(phone.get_by_role("alert")).to_contain_text("No vemos la fecha en las fotos.")


def test_the_date_that_is_read_wins(phone, photo, claude):
    claude.said.update(day="2020-05-04")
    open_photos(phone)
    phone.get_by_label("Abrir galería").set_input_files(photo)
    phone.get_by_role("button", name=READ).click()
    expect(phone.locator(".summary")).to_contain_text("4 may 2020")
    expect(phone.get_by_role("alert")).to_be_hidden()


def test_an_expense_finished_later_keeps_the_day_it_was_added(phone, photo):
    added = figures.today() - timedelta(days=3)
    phone.clock.set_system_time(f"{added.isoformat()}T12:00:00")
    open_photos(phone)
    phone.get_by_label("Hacer foto").set_input_files(photo)
    expect(phone.get_by_role("button", name=READ)).to_be_visible()
    phone.clock.set_system_time(datetime.now(UTC))
    close_draft(phone)
    phone.get_by_role("link", name="Revisar gasto").click()
    phone.get_by_role("button", name="Rellenar a mano").click()
    expect(phone.get_by_label("Fecha")).to_have_value(added.isoformat())


INVOICE = {
    "kind": "mantenimiento",
    "work": "Revisión",
    "units": "",
    "price": "",
    "note": "Aceite 5W30, 5 litros\nBujías\nDeducido: pastillas de freno delanteras",
}


def test_the_summary_of_an_invoice_is_found_without_coverage(traveler, photo, claude):
    claude.said.update(INVOICE)
    open_photos(traveler)
    traveler.get_by_label("Abrir galería").set_input_files(photo)
    traveler.get_by_role("button", name=READ).click()
    expect(traveler.locator(".summary")).to_contain_text("Deducido: pastillas de freno delanteras")
    traveler.get_by_role("button", name="Guardar gasto").click()
    expect(traveler.get_by_role("status")).to_contain_text("Gasto guardado.")
    set_offline(traveler, True)
    entry = traveler.get_by_role("link", name="Revisión")
    traveler.get_by_label("Buscar gastos").fill("FRENO bujias")
    expect(entry).to_contain_text("Bujías · Deducido: pastillas de freno delanteras")
    traveler.get_by_label("Buscar gastos").fill("embrague")
    expect(traveler.get_by_text("No hay gastos que coincidan.")).to_be_visible()
    traveler.get_by_label("Buscar gastos").fill("")
    traveler.get_by_role("link", name="Vehículos").click()
    traveler.locator("a.vehicle").first.click()
    traveler.get_by_label("Buscar en el historial").fill("pastillas")
    expect(entry).to_contain_text("Deducido: pastillas de freno delanteras")
    traveler.get_by_label("Buscar en el historial").fill("embrague")
    expect(traveler.get_by_text("No hay mantenimientos que coincidan.")).to_be_visible()


def test_a_tire_is_found_as_a_change_of_wheels(traveler, photo, claude):
    claude.said.update(INVOICE, kind="neumaticos", work="Cambio de ruedas", note="Neumático 120/70", doubtful=["work"])
    open_photos(traveler)
    traveler.get_by_label("Abrir galería").set_input_files(photo)
    traveler.get_by_role("button", name=READ).click()
    expect(traveler.get_by_role("heading", name="Revisa esto")).to_be_visible()
    expect(traveler.get_by_label("Qué se ha hecho")).to_have_value("Cambio de ruedas")
    traveler.get_by_role("button", name="Guardar gasto").click()
    expect(traveler.get_by_role("status")).to_contain_text("Gasto guardado.")
    traveler.goto("/gastos")
    traveler.get_by_label("Buscar gastos").fill("cambiar rueda")
    expect(traveler.get_by_role("link", name="Cambio de ruedas")).to_contain_text("Neumático 120/70")


def test_what_was_paid_before_buying_does_not_add_up(traveler):
    set_offline(traveler, True)
    traveler.goto("/vehiculos")
    traveler.locator("a.vehicle").first.click()
    traveler.get_by_role("link", name="Cambiar los datos").click()
    traveler.get_by_label("Lo compraste el").fill("2024-03-01")
    traveler.get_by_role("button", name="Guardar vehículo").click()
    expect(traveler.get_by_text("Desde que lo compraste: 1 mar 2024.")).to_be_visible()
    traveler.get_by_role("link", name="Apuntar gasto").click()
    traveler.get_by_role("link", name="Mantenimiento").click()
    traveler.get_by_label("Fecha").fill("2020-05-04")
    traveler.get_by_label("Importe").fill("600")
    traveler.get_by_label("Qué se ha hecho").fill("Distribución")
    traveler.get_by_role("button", name="Guardar gasto").click()
    expect(traveler.get_by_role("status")).to_contain_text("No suma, porque es de antes de tu compra.")
    set_offline(traveler, False)
    all_sent(traveler)
    traveler.goto("/gastos")
    traveler.get_by_label("Buscar gastos").fill("distribución")
    expect(traveler.get_by_role("link", name="Distribución")).to_contain_text("Antes de tu compra: no suma")
    expect(traveler.locator(".results .ends").first).to_have_text(re.compile(r"1 gasto\s*0,00\s€"))
    traveler.goto("/estadisticas?ver=mantenimiento")
    expect(traveler.locator(".big")).to_have_text(re.compile(r"0,00\s€"))
    expect(traveler.get_by_role("heading", name="Por tipo")).to_have_count(0)
    expect(traveler.get_by_role("link", name="Distribución")).to_be_visible()


def test_a_deduced_summary_is_checked_before_saving(phone, photo, claude):
    claude.said.update(INVOICE, doubtful=["note"])
    open_photos(phone)
    phone.get_by_label("Abrir galería").set_input_files(photo)
    phone.get_by_role("button", name=READ).click()
    expect(phone.get_by_role("heading", name="Revisa esto")).to_be_visible()
    expect(phone.get_by_label("Nota")).to_have_value(INVOICE["note"])


def test_changing_the_kind_keeps_a_tank_that_was_not_filled(phone, photo):
    open_photos(phone)
    phone.get_by_label("Abrir galería").set_input_files(photo)
    phone.get_by_role("button", name=READ).click()
    phone.get_by_label("He llenado el depósito").uncheck()
    phone.get_by_text("Cambiar algo").click()
    phone.get_by_label("Tipo de gasto").select_option("Repostaje")
    phone.get_by_label("Tipo de gasto").dispatch_event("change")
    expect(phone.get_by_role("heading", name="Revisa esto")).to_be_visible()
    expect(phone.get_by_label("He llenado el depósito")).not_to_be_checked()


def test_the_photos_are_not_sent_twice(traveler, photo, claude):
    set_offline(traveler, True)
    open_photos(traveler)
    traveler.get_by_label("Abrir galería").set_input_files(photo)
    traveler.get_by_role("button", name=READ).click()
    expect(traveler.get_by_role("status")).to_contain_text("No hemos podido leer las fotos.")
    traveler.context.set_offline(False)
    # The answer never arrives, so what is seen is the wait.
    traveler.route("**/leer", lambda _route: None)
    traveler.get_by_role("button", name=READ).click()
    expect(traveler.get_by_text("Leyendo las fotos…")).to_be_visible()
    expect(traveler.get_by_role("button", name=READ)).to_be_hidden()


def test_an_invented_address_does_not_break_the_app(phone):
    phone.goto("/estadisticas?ver=constructor")
    expect(phone.get_by_role("heading", name="en seis meses")).to_be_visible()


def test_a_file_that_is_not_a_photo(phone):
    open_photos(phone)
    broken = {"name": "foto.jpg", "mimeType": "image/jpeg", "buffer": b"nothing"}
    phone.get_by_label("Abrir galería").set_input_files(broken)
    expect(phone.get_by_role("alert")).to_contain_text("Prueba con otra.")
    expect(phone.get_by_role("button", name=READ)).to_be_hidden()


def enter(page, password="caballo lento sin prisa"):
    """Sign in and wait until the app may be used without coverage."""
    sign_in(page, "ana", password)
    expect(page.get_by_role("navigation", name="Secciones")).to_be_visible()
    page.evaluate("navigator.serviceWorker.ready.then(() => null)")


@pytest.fixture
def travelers(browser, address, phone):
    """Phones of Ana that may lose the coverage."""
    contexts, problems = [], []

    def create():
        contexts.append(browser.new_context(**PHONE, base_url=address))
        page = contexts[-1].new_page()
        page.on("pageerror", lambda error: problems.append(str(error)))
        enter(page)
        return page

    yield create
    for context in contexts:
        context.close()
    assert problems == []


@pytest.fixture
def traveler(travelers):
    """Phone of Ana that may lose the coverage."""
    return travelers()


def write_toll(page, amount):
    """Add a toll as a person would."""
    page.get_by_role("link", name="Apuntar un gasto").click()
    page.get_by_role("link", name="Passat").click()
    page.get_by_role("link", name="Peaje").click()
    page.get_by_label("Importe en €").fill(amount)
    page.get_by_role("button", name="Guardar gasto").click()
    expect(page.get_by_role("status")).to_contain_text("Gasto guardado.")


def set_offline(page, is_offline):
    """Lose the coverage or get it back, and wait until the app notices."""
    page.context.set_offline(is_offline)
    expect(page.get_by_role("button", name="Sin cobertura")).to_be_visible(visible=is_offline)


def all_sent(page, refused=0):
    """Wait until the server has everything of this phone, except the changes that it has to refuse."""
    waiting = """async () => {
        const { readCopy, unsentPhotos } = await import("/static/store.js");
        const { changes, expenses, vehicles } = await readCopy();
        const used = new Set([...expenses.flatMap((expense) => expense.photos), ...vehicles.map(({ photo }) => photo)]);
        const photos = (await unsentPhotos()).filter(({ code }) => used.has(code));
        return [...changes, ...photos].map((one) => Boolean(one.problem));
    }"""
    for _ in range(100):
        if page.evaluate(waiting) == [True] * refused:
            return
        page.wait_for_timeout(50)
    pytest.fail("The changes have not been sent")


def test_everything_works_without_coverage(traveler, phone):
    write_toll(traveler, "6,40")
    all_sent(traveler)
    set_offline(traveler, True)
    traveler.goto("/")
    expect(traveler.get_by_role("link", name="Peaje")).to_contain_text("6,40")
    traveler.get_by_role("link", name="Vehículos").click()
    traveler.get_by_role("link", name="Passat").click()
    traveler.get_by_role("button", name="Escribir nota").click()
    traveler.get_by_role("textbox", name="Notas").fill("Escrito en el garaje")
    save_window(traveler)
    expect(traveler.get_by_role("status")).to_contain_text("Se enviará cuando haya cobertura.")
    expect(traveler.get_by_text("Escrito en el garaje")).to_be_visible()
    traveler.goto("/vehiculos/nuevo")
    traveler.get_by_label("Nombre").fill("Moto")
    traveler.get_by_role("button", name="Guardar vehículo").click()
    expect(traveler.get_by_role("status")).to_contain_text("Vehículo guardado.")
    traveler.goto("/gastos")
    traveler.get_by_role("link", name="Peaje").click()
    traveler.get_by_text("Cambiar algo").click()
    traveler.get_by_label("Importe en €").fill("7,00")
    traveler.get_by_role("button", name="Guardar cambios").click()
    expect(traveler.get_by_role("status")).to_contain_text("Cambios guardados.")
    traveler.reload()
    expect(traveler.get_by_role("link", name="Peaje")).to_contain_text("7,00")
    traveler.get_by_role("button", name="Sin cobertura").click()
    expect(traveler.get_by_role("status")).to_contain_text("Hay 3 cambios esperando.")
    traveler.goto("/estadisticas")
    expect(traveler.get_by_role("heading", name="Estadísticas")).to_be_visible()
    assert traveler.evaluate("document.documentElement.scrollWidth") == 320

    set_offline(traveler, False)
    all_sent(traveler)
    phone.goto("/gastos")
    expect(phone.get_by_role("link", name="Peaje")).to_contain_text("7,00")
    phone.goto("/vehiculos")
    expect(phone.get_by_role("link", name="Moto")).to_be_visible()


def test_delete_without_coverage(traveler, phone):
    write_toll(traveler, "6,40")
    all_sent(traveler)
    set_offline(traveler, True)
    traveler.get_by_role("link", name="Peaje").click()
    traveler.get_by_text("Borrar gasto").first.click()
    traveler.get_by_role("button", name="Sí, borrar").click()
    expect(traveler.get_by_role("status")).to_contain_text("Gasto borrado.")
    traveler.goto("/vehiculos")
    traveler.get_by_role("link", name="Passat").click()
    traveler.get_by_role("link", name="Cambiar los datos").click()
    traveler.get_by_text("Borrar vehículo").first.click()
    traveler.get_by_role("button", name="Sí, borrar").click()
    expect(traveler.get_by_text("Todavía no has añadido ninguno.")).to_be_visible()
    set_offline(traveler, False)
    all_sent(traveler)
    phone.goto("/")
    expect(phone.get_by_role("heading", name="Hola, ana")).to_be_visible()


@pytest.mark.parametrize(("choice", "kept"), [("de este móvil", "1,00"), ("del servidor", "2,00")])
def test_the_same_expense_changed_in_two_phones(travelers, choice, kept):
    first, second = travelers(), travelers()
    write_toll(first, "6,40")
    all_sent(first)
    second.goto("/gastos")
    expect(second.get_by_role("link", name="Peaje")).to_contain_text("6,40")
    set_offline(first, True)
    for page, amount in ((first, "1,00"), (second, "2,00")):
        page.get_by_role("link", name="Peaje").click()
        page.get_by_text("Cambiar algo").click()
        page.get_by_label("Importe en €").fill(amount)
        page.get_by_role("button", name="Guardar cambios").click()
        expect(page.get_by_role("link", name="Peaje")).to_contain_text(amount)
    all_sent(second)
    set_offline(first, False)
    all_sent(first, refused=1)
    first.goto("/")
    first.get_by_role("link", name="Ver y elegir").click()
    expect(first.get_by_text("En este móvil: 1,00")).to_be_visible()
    expect(first.get_by_text("En el servidor: 2,00")).to_be_visible()
    assert first.evaluate("document.documentElement.scrollWidth") == 320
    first.get_by_role("button", name=f"Guardar lo {choice}").click()
    expect(first.get_by_text("Ya está todo igual en todas partes.")).to_be_visible()
    all_sent(first)
    for page in (first, second):
        page.goto("/gastos")
        expect(page.get_by_role("link", name="Peaje")).to_contain_text(kept)


def test_an_expense_of_a_vehicle_deleted_in_another_phone(travelers):
    first, second = travelers(), travelers()
    set_offline(first, True)
    write_toll(first, "6,40")
    second.goto("/vehiculos")
    second.get_by_role("link", name="Passat").click()
    second.get_by_role("link", name="Cambiar los datos").click()
    second.get_by_text("Borrar vehículo").first.click()
    second.get_by_role("button", name="Sí, borrar").click()
    expect(second.get_by_role("status")).to_contain_text("Vehículo borrado.")
    all_sent(second)
    set_offline(first, False)
    all_sent(first, refused=1)
    first.goto("/diferencias")
    expect(first.get_by_text("Has borrado su vehículo en otro móvil")).to_be_visible()
    first.get_by_role("button", name="Descartar").click()
    expect(first.get_by_text("Ya está todo igual en todas partes.")).to_be_visible()


def kept_in(page):
    """Return all that the phone keeps of the person."""
    return page.evaluate(
        """() => new Promise((resolve, reject) => {
            const request = indexedDB.open("lleno");
            request.onerror = () => reject(request.error);
            request.onsuccess = () => {
                const all = request.result.transaction("copies").objectStore("copies").getAll();
                all.onerror = () => reject(all.error);
                all.onsuccess = () => {
                    request.result.close();
                    resolve([all.result, localStorage.length]);
                };
            };
        })"""
    )


def test_leaving_deletes_what_the_phone_keeps(traveler):
    traveler.goto("/")
    traveler.get_by_role("button", name="Tu cuenta").click()
    traveler.get_by_role("button", name="Salir").click()
    expect(traveler.get_by_role("heading", name="Entrar")).to_be_visible()
    assert kept_in(traveler) == [[], 0]


def test_leaving_without_coverage_keeps_everything(traveler):
    set_offline(traveler, True)
    write_toll(traveler, "6,40")
    traveler.goto("/")
    traveler.get_by_role("button", name="Tu cuenta").click()
    traveler.get_by_role("button", name="Salir").click()
    expect(traveler.get_by_text("Si sales ahora, se pierden.")).to_be_visible()
    traveler.get_by_role("button", name="Salir y perderlo").click()
    expect(traveler.get_by_role("status")).to_contain_text("Para esto hace falta cobertura.")
    traveler.reload()
    expect(traveler.get_by_role("link", name="Peaje")).to_be_visible()


def test_a_closed_session_loses_nothing_and_shows_nothing(traveler):
    set_offline(traveler, True)
    write_toll(traveler, "6,40")
    traveler.context.clear_cookies()
    traveler.context.set_offline(False)
    expect(traveler.get_by_role("heading", name="Entrar")).to_be_visible()
    [copy], _ = kept_in(traveler)
    assert (copy["vehicles"], copy["expenses"], len(copy["changes"])) == ([], [], 1)
    enter(traveler)
    all_sent(traveler)
    traveler.goto("/gastos")
    expect(traveler.get_by_role("link", name="Peaje")).to_contain_text("6,40")


def test_what_waits_never_goes_to_another_person(traveler, settings):
    invite = "import os, store; print(store.Store(os.environ['LLENO_DB']).invite())"
    command = [sys.executable, "-c", invite]
    code = subprocess.run(command, cwd=ROOT, env=settings, capture_output=True, text=True, check=True).stdout
    set_offline(traveler, True)
    write_toll(traveler, "6,40")
    traveler.context.clear_cookies()
    traveler.context.set_offline(False)
    expect(traveler.get_by_role("heading", name="Entrar")).to_be_visible()
    traveler.get_by_role("link", name="Tengo una invitación").click()
    traveler.get_by_label("Código de la invitación").fill(code.strip())
    traveler.get_by_label("Nombre de usuario").fill("luis")
    traveler.get_by_label("Contraseña nueva").fill("cuatro nubes de verano")
    traveler.get_by_role("button", name="Crear cuenta").click()
    expect(traveler.get_by_role("heading", name="Hola, luis")).to_be_visible()
    traveler.goto("/gastos")
    expect(traveler.get_by_text("Todavía no hay ninguno.")).to_be_visible()


def test_photos_without_coverage_are_read_later(traveler, photo, claude):
    set_offline(traveler, True)
    open_photos(traveler)
    traveler.get_by_label("Abrir galería").set_input_files([photo, photo])
    traveler.get_by_role("button", name=READ).click()
    expect(traveler.get_by_text("Están guardadas en este móvil")).to_be_visible()
    traveler.goto("/")
    expect(traveler.get_by_role("listitem").first).to_contain_text("Gasto con 2 fotos")
    assert claude.asked == []
    set_offline(traveler, False)
    traveler.get_by_role("link", name="Revisar gasto").click()
    traveler.get_by_role("button", name=READ).click()
    expect(traveler.get_by_text("74,74")).to_be_visible()
    traveler.get_by_role("button", name="Guardar gasto").click()
    expect(traveler.get_by_role("status")).to_contain_text("Gasto guardado.")
    traveler.goto("/")
    expect(traveler.get_by_role("heading", name="Pendiente")).to_be_hidden()


def close_draft(page):
    """Leave an expense half done."""
    page.get_by_role("link", name="Cerrar").click()
    expect(page.get_by_role("heading", name="Pendiente")).to_be_visible()


def test_an_expense_left_half_done_goes_on(phone, photo, claude):
    open_photos(phone)
    phone.get_by_label("Hacer foto").set_input_files(photo)
    expect(phone.get_by_role("button", name="Leer la foto")).to_be_visible()
    close_draft(phone)
    assert claude.asked == []
    phone.get_by_role("link", name="Revisar gasto").click()
    phone.get_by_label("Hacer foto").set_input_files(photo)
    phone.get_by_role("button", name="Leer las 2 fotos").click()
    phone.get_by_text("Cambiar algo").click()
    phone.get_by_label("Sitio").fill("Gasolinera de prueba")
    phone.get_by_label("He llenado el depósito").uncheck()
    phone.wait_for_timeout(500)
    close_draft(phone)
    expect(phone.get_by_role("listitem").first).to_contain_text("Repostaje · 74,74")
    phone.reload()
    phone.get_by_role("link", name="Revisar gasto").click()
    expect(phone.locator(".summary")).to_contain_text("Gasolinera de prueba")
    expect(phone.get_by_label("He llenado el depósito")).not_to_be_checked()
    assert len(claude.asked) == 1
    phone.get_by_text("Añadir o quitar fotos").click()
    phone.get_by_label("Hacer foto").set_input_files(photo)
    expect(phone.get_by_role("button", name="Quitar foto 3")).to_be_visible()
    phone.get_by_role("button", name="Leer las fotos otra vez").click()
    expect(phone.locator(".summary")).not_to_contain_text("Gasolinera de prueba")
    assert len(claude.asked[1]["messages"][0]["content"]) == 4
    phone.get_by_role("button", name="Guardar gasto").click()
    phone.get_by_role("link", name="Repostaje").click()
    seen_photos(phone, 3)


def test_the_photos_of_an_expense_that_is_filled_by_hand(traveler, photo, claude):
    set_offline(traveler, True)
    open_photos(traveler)
    traveler.get_by_label("Hacer foto").set_input_files(photo)
    traveler.get_by_role("button", name="Rellenar a mano").click()
    expect(traveler.get_by_role("heading", name="Rellena esto")).to_be_visible()
    expect(traveler.get_by_role("alert")).to_be_hidden()
    traveler.get_by_label("Tipo de gasto").select_option("peaje")
    traveler.get_by_label("Importe en €").fill("6,40")
    traveler.get_by_role("button", name="Guardar gasto").click()
    traveler.get_by_role("link", name="Peaje").click()
    seen_photos(traveler, 1)
    assert claude.asked == []


def test_the_answer_does_not_interrupt_whoever_went_on(traveler, photo):
    waiting = []
    traveler.route("**/leer", waiting.append)
    open_photos(traveler)
    traveler.get_by_label("Hacer foto").set_input_files(photo)
    traveler.get_by_role("button", name=READ).click()
    expect(traveler.get_by_text("Leyendo las fotos…")).to_be_visible()
    traveler.get_by_role("link", name="Cerrar").click()
    traveler.get_by_role("link", name="Vehículos").click()
    traveler.get_by_role("link", name="Añadir vehículo").click()
    traveler.get_by_label("Nombre").fill("Moto")
    with traveler.expect_response("**/leer"):
        waiting[0].continue_()
    traveler.wait_for_timeout(300)
    expect(traveler.get_by_label("Nombre")).to_have_value("Moto")
    traveler.goto("/")
    expect(traveler.get_by_role("listitem").first).to_contain_text("Repostaje · 74,74")


def test_a_draft_without_photos_goes_away(phone, photo):
    open_photos(phone)
    phone.get_by_label("Hacer foto").set_input_files([photo])
    phone.get_by_role("button", name="Quitar foto 1").click()
    expect(phone.get_by_role("button", name=READ)).to_be_hidden()
    expect(phone.get_by_role("button", name="Rellenar a mano")).to_be_hidden()
    phone.get_by_role("link", name="Cerrar").click()
    expect(phone.get_by_role("heading", name="Últimos gastos")).to_be_visible()
    expect(phone.get_by_role("heading", name="Pendiente")).to_be_hidden()


def test_a_draft_that_does_not_fit_in_the_phone(phone, photo, claude):
    open_photos(phone)
    phone.get_by_label("Hacer foto").set_input_files(photo)
    expect(phone.get_by_role("button", name=READ)).to_be_visible()
    phone.evaluate(
        """() => {
            window.put = IDBObjectStore.prototype.put;
            IDBObjectStore.prototype.put = () => { throw new Error('Full'); };
        }"""
    )
    phone.get_by_role("button", name="Rellenar a mano").click()
    expect(phone.get_by_role("alert")).to_contain_text("No hemos podido guardarlo")
    phone.get_by_label("Hacer foto").set_input_files(photo)
    phone.get_by_role("button", name="Leer las 2 fotos").click()
    phone.wait_for_timeout(300)
    expect(phone.get_by_role("alert")).to_contain_text("No hemos podido guardarlo")
    assert claude.asked == []
    phone.evaluate("() => { IDBObjectStore.prototype.put = window.put; }")
    phone.get_by_role("button", name="Leer las 2 fotos").click()
    expect(phone.get_by_role("heading", name="¿Está bien?")).to_be_visible()
    seen_photos(phone, 2)


def test_five_photos_at_most(phone, photo):
    open_photos(phone)
    phone.get_by_label("Abrir galería").set_input_files([photo] * 6)
    expect(phone.get_by_role("button", name="Quitar foto")).to_have_count(5)
    expect(phone.get_by_label("Hacer foto")).to_be_hidden()
    phone.get_by_role("button", name="Quitar foto 5").click()
    expect(phone.get_by_text("Hacer foto")).to_be_visible()


def seen_photos(page, count):
    """Check how many photos of the expense are really drawn."""
    images = page.locator(".photos img:visible")
    expect(images).to_have_count(count)
    for image in images.all():
        expect(image).to_have_js_property("naturalWidth", 1800)


def test_the_photos_stay_with_the_expense(travelers, photo):
    here, there = travelers(), travelers()
    set_offline(here, True)
    here.goto("/")
    here.get_by_role("link", name="Apuntar un gasto").click()
    here.get_by_role("link", name="Passat").click()
    here.get_by_role("link", name="Peaje").click()
    here.get_by_label("Importe en €").fill("1")
    here.get_by_text("nota y fotos").click()
    here.get_by_label("Abrir galería").set_input_files([photo, photo])
    here.get_by_role("button", name="Guardar gasto").click()
    here.get_by_role("link", name="Peaje").click()
    seen_photos(here, 2)
    here.goto("/gastos")
    set_offline(here, False)
    all_sent(here)
    there.goto("/gastos")
    there.get_by_role("link", name="Peaje").click()
    seen_photos(there, 2)
    # A form does not move while someone writes, so it does not show whether there is coverage.
    there.context.set_offline(True)
    there.reload()
    seen_photos(there, 2)
    there.context.set_offline(False)
    there.get_by_text("Cambiar algo").click()
    there.get_by_role("button", name="Quitar foto 2").click()
    there.get_by_label("Importe en €").fill("2")
    there.get_by_role("button", name="Guardar cambios").click()
    expect(there.get_by_role("status")).to_contain_text("Cambios guardados.")
    all_sent(there)
    here.goto("/gastos")
    here.reload()
    expect(here.get_by_role("link", name="Peaje")).to_contain_text("2,00")
    here.get_by_role("link", name="Peaje").click()
    seen_photos(here, 1)


def test_a_photo_that_was_never_here_needs_coverage(travelers, photo, claude):
    here, there = travelers(), travelers()
    open_photos(here)
    here.get_by_label("Abrir galería").set_input_files(photo)
    here.get_by_role("button", name=READ).click()
    here.get_by_role("button", name="Guardar gasto").click()
    expect(here.get_by_role("status")).to_contain_text("Gasto guardado.")
    all_sent(here)
    there.goto("/gastos")
    expect(there.get_by_role("link", name="Repostaje")).to_be_visible()
    set_offline(there, True)
    there.get_by_role("link", name="Repostaje").click()
    expect(there.get_by_text("Hace falta cobertura para verla").first).to_be_visible()
    there.context.set_offline(False)
    there.reload()
    seen_photos(there, 1)


def test_a_photo_that_the_server_refuses_does_not_stop_the_rest(traveler, photo):
    traveler.route("**/fotos/*", lambda route: route.fulfill(json={"saved": False}))
    open_photos(traveler)
    traveler.get_by_role("link", name="Peaje").click()
    traveler.get_by_label("Importe en €").fill("1")
    traveler.get_by_text("nota y fotos").click()
    traveler.get_by_label("Abrir galería").set_input_files(photo)
    expect(traveler.get_by_role("button", name="Quitar foto 1")).to_be_visible()
    traveler.get_by_role("button", name="Guardar gasto").click()
    expect(traveler.get_by_role("status")).to_contain_text("Gasto guardado.")
    all_sent(traveler)
    traveler.get_by_role("link", name="Peaje").click()
    seen_photos(traveler, 1)


OLD_PHOTOS = """() => new Promise((resolve) => {
    indexedDB.open("lleno").onsuccess = ({ target: { result: database } }) => {
        const store = database.transaction("photos", "readwrite").objectStore("photos");
        store.getAll().onsuccess = ({ target: { result: [lost, { bytes, ...good }] } }) => {
            store.put({ ...lost, bytes: undefined, blob: new Blob(["lost"]) });
            store.put({ ...good, blob: new Blob([bytes], { type: "image/jpeg" }) });
        };
        store.transaction.oncomplete = () => { database.close(); resolve(); };
    };
})"""
# Safari never ends reading some of the photos that the versions before 0.8 kept.
LOSE_PHOTOS = """
const read = Blob.prototype.arrayBuffer;
Blob.prototype.arrayBuffer = function () { return this.size === 4 ? new Promise(() => {}) : read.call(this); };
"""


def test_a_lost_photo_does_not_stop_the_expenses(traveler, photo):
    set_offline(traveler, True)
    open_photos(traveler)
    traveler.get_by_role("link", name="Peaje").click()
    traveler.get_by_label("Importe en €").fill("1")
    traveler.get_by_text("nota y fotos").click()
    traveler.get_by_label("Abrir galería").set_input_files([photo, photo])
    expect(traveler.get_by_role("button", name="Quitar foto 2")).to_be_visible()
    traveler.get_by_role("button", name="Guardar gasto").click()
    expect(traveler.get_by_role("status")).to_contain_text("Gasto guardado.")
    traveler.evaluate(OLD_PHOTOS)
    traveler.add_init_script(LOSE_PHOTOS)
    traveler.context.set_offline(False)
    with traveler.expect_response("**/fotos/*", timeout=15_000) as sent:
        traveler.goto("/gastos")
    assert sent.value.json() == {"saved": True}
    expect(traveler.get_by_role("button", name="Sin cobertura")).to_be_hidden()
    traveler.get_by_role("link", name="Peaje").click()
    expect(traveler.get_by_text("Esta foto no se ha guardado bien.").first).to_be_visible(timeout=15_000)
    seen_photos(traveler, 1)


def test_a_photo_that_fails_does_not_stop_the_others(traveler, photo):
    set_offline(traveler, True)
    open_photos(traveler)
    traveler.get_by_role("link", name="Peaje").click()
    traveler.get_by_label("Importe en €").fill("1")
    traveler.get_by_text("nota y fotos").click()
    traveler.get_by_label("Abrir galería").set_input_files([photo, photo])
    expect(traveler.get_by_role("button", name="Quitar foto 2")).to_be_visible()
    traveler.get_by_role("button", name="Guardar gasto").click()
    expect(traveler.get_by_role("status")).to_contain_text("Gasto guardado.")
    asked = []

    def fail_the_first(route):
        asked.append(route.request.url)
        if route.request.url == asked[0]:
            route.fulfill(status=500)
        else:
            route.continue_()

    traveler.route("**/fotos/*", fail_the_first)
    traveler.context.set_offline(False)
    with traveler.expect_response(lambda answer: "/fotos/" in answer.url and answer.ok) as sent:
        traveler.goto("/gastos")
    assert sent.value.json() == {"saved": True}
    expect(traveler.get_by_role("button", name="Sin cobertura")).to_be_hidden()
    traveler.get_by_role("button", name="Fotos por enviar").click()
    expect(traveler.get_by_role("status")).to_contain_text("Faltan fotos por enviar.")
    traveler.unroute("**/fotos/*")
    traveler.reload()
    all_sent(traveler)
    expect(traveler.get_by_role("button", name="Fotos por enviar")).to_be_hidden()


def test_a_saved_expense_is_seen_before_changing_it(phone, photo):
    open_photos(phone)
    phone.get_by_role("link", name="Repostaje").click()
    phone.get_by_label("Importe en €").fill("74,74")
    phone.get_by_text("nota y fotos").click()
    phone.get_by_label("Abrir galería").set_input_files(photo)
    expect(phone.get_by_role("button", name="Quitar foto 1")).to_be_visible()
    phone.get_by_role("button", name="Guardar gasto").click()
    phone.get_by_role("link", name="Repostaje").click()
    expect(phone.locator(".paid")).to_contain_text("74,74")
    expect(phone.locator(".full")).to_be_visible()
    seen_photos(phone, 1)
    save = phone.get_by_role("button", name="Guardar cambios")
    remove = phone.get_by_role("button", name="Quitar foto 1")
    for hidden in (save, remove, phone.get_by_label("Importe en €")):
        expect(hidden).to_be_hidden()
    assert phone.evaluate("document.documentElement.scrollWidth") == 320
    phone.get_by_text("Cambiar algo").click()
    expect(phone.locator(".summary")).to_be_hidden()
    seen_photos(phone, 1)
    remove.click()
    phone.get_by_label("Tipo de gasto").select_option("peaje")
    expect(save).to_be_visible()
    save.click()
    phone.get_by_role("link", name="Peaje").click()
    expect(phone.locator(".paid")).to_contain_text("74,74")
    seen_photos(phone, 0)


def left_photos(page, count):
    """Wait until the phone keeps this many photos."""
    kept = """() => new Promise((resolve) => {
        indexedDB.open("lleno").onsuccess = ({ target: { result: database } }) => {
            const asked = database.transaction("photos").objectStore("photos").count();
            asked.onsuccess = () => { database.close(); resolve(asked.result); };
        };
    })"""
    for _ in range(100):
        if page.evaluate(kept) == count:
            return
        page.wait_for_timeout(50)
    pytest.fail(f"The phone does not keep {count} photos")


def test_the_photos_of_a_deleted_expense_are_not_sent_and_leave_the_phone(traveler, photo):
    sent = []
    traveler.on("request", lambda request: sent.append(request.url) if "/fotos/" in request.url else None)
    set_offline(traveler, True)
    open_photos(traveler)
    traveler.get_by_role("link", name="Peaje").click()
    traveler.get_by_label("Importe en €").fill("1")
    traveler.get_by_text("nota y fotos").click()
    traveler.get_by_label("Abrir galería").set_input_files(photo)
    expect(traveler.get_by_role("button", name="Quitar foto 1")).to_be_visible()
    traveler.get_by_role("button", name="Guardar gasto").click()
    traveler.get_by_role("link", name="Peaje").click()
    traveler.get_by_text("Borrar gasto", exact=True).click()
    traveler.get_by_role("button", name="Sí, borrar").click()
    set_offline(traveler, False)
    all_sent(traveler)
    left_photos(traveler, 1)
    traveler.clock.set_fixed_time(datetime.now(UTC) + timedelta(days=2))
    traveler.goto("/")
    left_photos(traveler, 0)
    assert sent == []


def undo(page):
    """Go back on what has just been done."""
    page.get_by_role("status").get_by_role("button", name="Deshacer").click()
    expect(page.get_by_role("status")).to_contain_text("Hemos deshecho el cambio.")


def test_a_discarded_expense_comes_back(traveler, photo):
    set_offline(traveler, True)
    open_photos(traveler)
    traveler.get_by_label("Abrir galería").set_input_files(photo)
    expect(traveler.get_by_role("heading", name="Fotos del gasto")).to_be_visible()
    traveler.goto("/")
    traveler.get_by_role("button", name="Descartar").click()
    expect(traveler.get_by_role("status")).to_contain_text("Gasto descartado.")
    expect(traveler.get_by_role("heading", name="Pendiente")).to_be_hidden()
    undo(traveler)
    traveler.reload()
    traveler.get_by_role("link", name="Revisar gasto").click()
    seen_photos(traveler, 1)
    traveler.goto("/")
    traveler.get_by_role("button", name="Descartar").click()
    expect(traveler.get_by_role("status")).to_contain_text("Gasto descartado.")
    traveler.reload()
    expect(traveler.get_by_role("heading", name="Últimos gastos")).to_be_visible()
    expect(traveler.get_by_role("heading", name="Pendiente")).to_be_hidden()


def test_a_saved_expense_is_undone(phone, photo):
    open_photos(phone)
    phone.get_by_label("Abrir galería").set_input_files(photo)
    phone.get_by_role("button", name=READ).click()
    phone.get_by_role("button", name="Guardar gasto").click()
    expect(phone.get_by_role("link", name="Repostaje")).to_be_visible()
    all_sent(phone)
    undo(phone)
    expect(phone.get_by_role("link", name="Repostaje")).to_have_count(0)
    all_sent(phone)
    phone.goto("/")
    phone.get_by_role("link", name="Revisar gasto").click()
    expect(phone.locator(".paid")).to_contain_text("74,74")
    seen_photos(phone, 1)


def test_a_change_is_undone(phone):
    phone.goto("/")
    write_toll(phone, "6,40")
    phone.get_by_role("link", name="Peaje").click()
    phone.get_by_text("Cambiar algo").click()
    phone.get_by_label("Importe en €").fill("7")
    phone.get_by_role("button", name="Guardar cambios").click()
    expect(phone.get_by_role("link", name="Peaje")).to_contain_text("7,00")
    undo(phone)
    expect(phone.get_by_role("link", name="Peaje")).to_contain_text("6,40")
    phone.get_by_role("link", name="Vehículos").click()
    phone.get_by_role("link", name="Passat").click()
    add_part(phone, "Aceite", "5W-30")
    undo(phone)
    expect(phone.get_by_role("button", name="Aceite")).to_have_count(0)
    all_sent(phone)


def test_the_notices_are_just_above_the_bar(phone):
    phone.goto("/")
    write_toll(phone, "6,40")
    # The screen is drawn again once the expense is sent.
    all_sent(phone)
    notice, bar = (phone.locator(one).bounding_box() for one in (".notice", "nav"))
    assert 0 <= bar["y"] - notice["y"] - notice["height"] < 20
    leave = phone.get_by_role("button", name="Quitar aviso")
    size = leave.bounding_box()
    assert min(size["width"], size["height"]) >= 44
    leave.click()
    expect(phone.locator(".notice")).to_have_count(0)
    # It only takes the notice away: what was saved stays.
    expect(phone.get_by_role("link", name="Peaje")).to_be_visible()


def test_the_pencil_is_on_the_right(phone):
    phone.goto("/vehiculos")
    phone.get_by_role("link", name="Passat").click()
    pencil = phone.get_by_role("link", name="Cambiar los datos del vehículo").bounding_box()
    title = phone.get_by_role("heading", name="Passat").bounding_box()
    assert title["x"] + title["width"] <= pencil["x"]
    assert pencil["x"] + pencil["width"] > 320 - 24


def test_leaving_a_form_asks_first(phone):
    open_photos(phone)
    phone.get_by_role("link", name="Peaje").click()
    phone.get_by_role("link", name="Volver").click()
    phone.get_by_role("link", name="Peaje").click()
    phone.get_by_label("Importe en €").fill("6,40")
    phone.get_by_role("link", name="Cerrar").click()
    phone.get_by_role("button", name="Seguir escribiendo").click()
    expect(phone.get_by_role("dialog")).to_have_count(0)
    expect(phone.get_by_label("Importe en €")).to_have_value("6,40")
    phone.get_by_role("link", name="Cerrar").click()
    phone.get_by_role("link", name="Salir sin guardar").click()
    expect(phone.get_by_role("heading", name="Últimos gastos")).to_be_visible()


def test_the_field_that_is_wrong_says_what_to_do(phone):
    open_photos(phone)
    phone.get_by_role("link", name="Peaje").click()
    save = phone.get_by_role("button", name="Guardar gasto")
    save.click()
    expect(phone.locator(".amount").get_by_role("alert")).to_contain_text("Escribe cuánto has pagado")
    phone.get_by_label("Importe en €").fill("6,40")
    expect(phone.get_by_role("alert")).to_have_count(0)
    phone.get_by_text("nota y fotos").click()
    phone.get_by_label("Kilómetros").fill("muchos")
    phone.locator(".more").evaluate("(more) => { more.open = false; }")
    save.click()
    # The field is where nobody sees it, so it is opened.
    expect(phone.get_by_role("alert")).to_contain_text("Escribe un número sin decimales")
    phone.get_by_label("Kilómetros").fill("")
    save.click()
    expect(phone.get_by_role("status")).to_contain_text("Gasto guardado.")


def fill_tank(page, amount, units, km, day, vehicle="Passat"):
    """Add a tank that was filled."""
    page.goto("/apuntar")
    page.get_by_role("link", name=vehicle).click()
    page.get_by_role("link", name="Repostaje").click()
    page.get_by_label("Importe en €").fill(amount)
    page.get_by_label("Fecha").fill(day.isoformat())
    page.get_by_label("Litros").fill(units)
    page.get_by_label("Kilómetros").fill(km)
    page.get_by_role("button", name="Guardar gasto").click()
    expect(page.get_by_role("status")).to_contain_text("Gasto guardado.")


def test_the_figures_say_what_has_changed(phone):
    today = figures.today()
    fill_tank(phone, "70", "50", "1000", today - timedelta(days=9))
    phone.goto("/estadisticas")
    expect(phone.get_by_role("heading", name="El último litro costó")).to_be_visible()
    for liters, title in (("48,28", "ha subido 5 céntimos"), ("51,85", "ha bajado 5 céntimos")):
        fill_tank(phone, "70", liters, "2000", today)
        phone.goto("/estadisticas")
        expect(phone.get_by_role("heading", name=title)).to_be_visible()
        # With only one fuel, its cost is the total.
        expect(phone.get_by_role("heading", name="Coste")).to_have_count(1)
        expect(phone.get_by_role("link", name="Passat").first).to_contain_text("L cada 100")
        assert phone.evaluate("document.documentElement.scrollWidth") == 320
        phone.goto("/gastos")
        phone.get_by_role("link", name="Repostaje").first.click()
        phone.get_by_text("Borrar gasto").first.click()
        phone.get_by_role("button", name="Sí, borrar").click()
        expect(phone.get_by_role("status")).to_contain_text("Gasto borrado.")


def test_the_price_of_the_pump_is_shown_as_it_was(phone):
    phone.goto("/apuntar")
    phone.get_by_role("link", name="Passat").click()
    phone.get_by_role("link", name="Repostaje").click()
    phone.get_by_label("Importe en €").fill("9,86")
    phone.get_by_label("Litros").fill("8,22")
    phone.get_by_text("Precio del litro, sitio").click()
    phone.get_by_label("€ por litro").fill("1,199")
    phone.get_by_role("button", name="Guardar gasto").click()
    expect(phone.get_by_role("status")).to_contain_text("Gasto guardado.")
    phone.goto("/estadisticas")
    liter = phone.locator(".card", has=phone.get_by_role("heading", name="El último litro costó"))
    expect(liter.locator(".big")).to_have_text(re.compile(r"1,199\s€"))


def refuel(phone, *fills):
    """Save the refuelings of the only vehicle: how many days ago, euro cents, hundredths of a liter and kilometers."""
    phone.evaluate(
        """async (fills) => {
            const { change, newCode, view } = await import("/static/copy.js");
            const { updateCopy } = await import("/static/store.js");
            const empty = { price: null, work: "", place: "", note: "", photos: [] };
            await updateCopy((copy) => {
                const [{ code: vehicle }] = view(copy).vehicles;
                for (const [day, cents, hundredths, km, is_full] of fills) {
                    const value = { ...empty, vehicle, kind: "repostaje", day, cents, hundredths, km, is_full };
                    change(copy, { type: "expense", code: newCode(), value, seen: "" });
                }
            });
        }""",
        [[(figures.today() - timedelta(days=ago)).isoformat(), *rest] for ago, *rest in fills],
    )


def open_costs(phone):
    """Go from the vehicle to what it uses and costs."""
    phone.goto("/vehiculos")
    phone.get_by_role("link", name="Passat").click()
    phone.get_by_role("link", name="Ver consumo y costes").click()
    expect(phone.get_by_role("heading", name="Consumo y costes")).to_be_visible()


def test_what_a_vehicle_uses_and_costs(phone):
    usual = [(80 - 10 * i, 8000, 5000, 1000 * (i + 1), True) for i in range(6)]
    refuel(phone, *usual, (20, 11200, 7000, 7000, True), (10, 4000, 2500, 7500, False), (9, 4000, None, 8000, True))
    open_costs(phone)
    cost = phone.locator(".card", has=phone.get_by_role("heading", name="Cada kilómetro te cuesta"))
    expect(cost).to_contain_text(re.compile(r"0,08\s€"))
    expect(cost).to_contain_text(re.compile(r"592,00\s€ en 7\.000\skm"))
    expect(cost).to_contain_text("Aún no hay un año de datos")
    used = phone.locator(".card", has=phone.get_by_role("heading", name="Gasta de media"))
    expect(used).to_contain_text(re.compile(r"5,3\sL"))
    fills = phone.locator(".fill")
    expect(fills).to_have_count(6)
    expect(fills.nth(0)).to_contain_text("Sin litros")
    expect(fills.nth(1)).to_contain_text("Sin llenar")
    expect(fills.nth(2)).to_contain_text(re.compile(r"Un 40\s% más de lo normal"))
    phone.get_by_role("button", name="Ver los 9 repostajes").click()
    expect(fills).to_have_count(9)
    expect(fills.nth(6)).to_be_focused()
    expect(fills.nth(8)).to_contain_text("Desde aquí empezamos a contar.")
    assert phone.evaluate("document.documentElement.scrollWidth") == 320
    phone.get_by_text("Ver cómo lo calculamos").click()
    expect(phone.get_by_text("sin contar la compra")).to_be_visible()
    fills.nth(2).click()
    expect(phone.locator(".paid")).to_contain_text("112,00")


def test_the_charts_tell_each_refueling(phone):
    refuel(phone, *((60 - 10 * i, 8000 + 100 * i, 5000, 1000 * (i + 1), True) for i in range(5)))
    open_costs(phone)
    said, chart = phone.locator(".said"), phone.get_by_role("slider")
    expect(said).to_contain_text(re.compile(r"5,0\sL cada 100\skm"))
    phone.get_by_role("button", name="Precio").click()
    expect(said).to_contain_text(re.compile(r"1,680\s€ el litro"))
    box = chart.bounding_box()
    chart.click(position={"x": 5, "y": box["height"] / 2})
    expect(said).to_contain_text(re.compile(r"1,600\s€ el litro"))
    chart.press("ArrowRight")
    expect(said).to_contain_text(re.compile(r"1,620\s€ el litro"))
    expect(chart).to_have_attribute("aria-valuetext", re.compile("1,620"))
    phone.get_by_role("button", name="Kilómetros").click()
    expect(phone.locator(".chart")).to_contain_text("1.000")
    expect(phone.get_by_role("button", name="Kilómetros")).to_have_attribute("aria-pressed", "true")


def test_without_refuelings_it_says_what_is_missing(phone):
    phone.goto("/vehiculos")
    phone.get_by_role("link", name="Passat").click()
    expect(phone.get_by_text("apunta dos depósitos llenos")).to_be_visible()
    phone.goto(f"{phone.url}/costes")
    expect(phone.get_by_role("heading", name="Todavía faltan datos")).to_be_visible()
    phone.get_by_role("link", name="Apuntar repostaje").click()
    expect(phone.get_by_role("heading", name="Repostaje")).to_be_visible()
    phone.goto("/vehiculos/otro/costes")
    expect(phone.get_by_role("heading", name="Esto ya no está")).to_be_visible()


def seen_picture(page, count=1):
    """Check that the photos of the vehicles can be seen."""
    pictures = page.locator("img.picture")
    expect(pictures).to_have_count(count)
    for index in range(count):
        expect(pictures.nth(index)).to_have_js_property("complete", True)
        expect(pictures.nth(index)).not_to_have_js_property("naturalWidth", 0)


def test_the_photo_of_a_vehicle(travelers, photo):
    here, there = travelers(), travelers()
    set_offline(here, True)
    here.goto("/vehiculos")
    here.get_by_role("link", name="Passat").click()
    here.get_by_label("Añadir foto").set_input_files({**photo, "buffer": b"text"})
    expect(here.get_by_role("alert")).to_contain_text("No podemos abrir esa foto.")
    here.get_by_label("Añadir foto").set_input_files(photo)
    expect(here.get_by_role("status")).to_contain_text("Foto guardada.")
    expect(here.get_by_role("img", name="Foto de Passat")).to_be_visible()
    seen_picture(here)
    here.goto("/vehiculos")
    seen_picture(here)
    set_offline(here, False)
    all_sent(here)
    there.goto("/vehiculos")
    seen_picture(there)
    there.get_by_role("link", name="Passat").click()
    seen_picture(there)
    there.get_by_role("button", name="Cambiar foto").click()
    there.get_by_label("Elegir otra foto").set_input_files(photo)
    expect(there.get_by_role("dialog")).to_have_count(0)
    seen_picture(there)
    there.get_by_role("button", name="Cambiar foto").click()
    there.get_by_role("button", name="Quitar foto").click()
    expect(there.get_by_role("status")).to_contain_text("Foto quitada.")
    seen_picture(there, 0)
    all_sent(there)
    left_photos(there, 0)


def test_a_photo_of_a_vehicle_that_cannot_be_seen(travelers, photo):
    here, there = travelers(), travelers()
    here.goto("/vehiculos")
    here.get_by_role("link", name="Passat").click()
    here.get_by_label("Añadir foto").set_input_files(photo)
    expect(here.get_by_role("status")).to_contain_text("Foto guardada.")
    all_sent(here)
    there.route("**/fotos/*", lambda route: route.abort())
    there.goto("/vehiculos")
    seen_picture(there, 0)
    there.get_by_role("link", name="Passat").click()
    expect(there.get_by_text("Hace falta cobertura para verla")).to_be_visible()
    expect(there.get_by_role("button", name="Cambiar foto")).to_be_visible()


def test_a_photo_of_a_vehicle_that_does_not_fit(phone, photo):
    phone.goto("/vehiculos")
    phone.get_by_role("link", name="Passat").click()
    expect(phone.get_by_label("Añadir foto")).to_be_attached()
    phone.evaluate("() => { IDBObjectStore.prototype.put = () => { throw new Error('Full'); }; }")
    phone.get_by_label("Añadir foto").set_input_files(photo)
    expect(phone.get_by_role("alert")).to_contain_text("No hemos podido guardarlo")
    seen_picture(phone, 0)


def test_each_fuel_has_its_own_price(phone):
    today = figures.today()
    phone.goto("/vehiculos/nuevo")
    phone.get_by_label("Nombre").fill("Scooter")
    phone.get_by_role("radio", name="Diésel").check()
    phone.get_by_role("button", name="Guardar vehículo").click()
    expect(phone.get_by_role("status")).to_contain_text("Vehículo guardado.")
    fill_tank(phone, "80", "50", "1000", today - timedelta(days=1))
    fill_tank(phone, "12", "10", "500", today, "Scooter")
    phone.goto("/estadisticas")
    cost = phone.locator(".card", has=phone.get_by_role("heading", name="Coste total"))
    expect(cost.locator(".big")).to_have_text([re.compile("92,00"), re.compile("92,00")])
    for fuel, spent, price, vehicle in (
        ("Gasolina", "80,00", "1,600", "Passat"),
        ("Diésel", "12,00", "1,200", "Scooter"),
    ):
        section = phone.locator("section", has=phone.get_by_role("heading", name=fuel, exact=True))
        expect(section.locator(".big")).to_have_text([re.compile(one) for one in (spent, spent, rf"{price}\s€")])
        expect(section).to_contain_text(vehicle)
    expect(phone.get_by_role("heading", name="El litro ha")).to_have_count(0)


def test_the_bar_stays_in_place_when_scrolling(phone):
    for day in range(1, 9):
        fill_tank(phone, "70", "50", str(1000 * day), figures.today() - timedelta(days=9 - day))
    phone.goto("/estadisticas")
    bar = phone.get_by_role("navigation", name="Secciones")
    main = phone.locator("main")
    before = bar.bounding_box()
    assert before["y"] + before["height"] == 640
    main.evaluate("(main) => main.scrollTo(0, main.scrollHeight)")
    assert main.evaluate("(main) => main.scrollTop") > 0
    # The page itself does not move, which is what used to take the bar with it.
    phone.evaluate("scrollTo(0, 500)")
    assert phone.evaluate("scrollY") == 0
    assert bar.bounding_box() == before
    last = phone.locator("main .entry").last.bounding_box()
    assert last["y"] + last["height"] <= before["y"]
    # What arrives from the server does not move whoever is reading, and another screen starts at the top.
    height = main.evaluate("(main) => main.scrollTop")
    phone.evaluate("dispatchEvent(new Event('offline'))")
    expect(phone.get_by_role("button", name="Sin cobertura")).to_be_attached()
    assert main.evaluate("(main) => main.scrollTop") == height
    phone.get_by_role("link", name="Gastos").click()
    expect(phone.get_by_role("heading", name="Gastos", level=1)).to_be_visible()
    assert main.evaluate("(main) => main.scrollTop") == 0


def test_paperwork_and_the_road_have_their_own_figures(phone):
    paid = (("Seguro", "300"), ("ITV", "45"), ("Impuesto", "60"), ("Compra", "20"), ("Peaje", "7"), ("Parking", "3"))
    for kind, amount in (*paid, ("Multa", "100"), ("Otro", "9")):
        phone.goto("/apuntar")
        phone.get_by_role("link", name="Passat").click()
        phone.get_by_role("link", name=kind, exact=True).click()
        phone.get_by_label("Importe en €").fill(amount)
        if kind == "Otro":
            phone.get_by_label("Qué es").fill("Lavado")
        phone.get_by_role("button", name="Guardar gasto").click()
        expect(phone.get_by_role("status")).to_contain_text("Gasto guardado.")
    phone.goto("/estadisticas")
    tabs = phone.locator(".tabs a")
    expect(tabs).to_have_text(["Combustible", "Mantenimiento", "Papeles", "En ruta"])
    for name, total, count in (("Papeles", "425,00", 4), ("En ruta", "119,00", 4), ("Mantenimiento", "0,00", 0)):
        tabs.filter(has_text=name).click()
        expect(tabs.filter(has_text=name)).to_have_attribute("aria-current", "true")
        expect(phone.locator(".big").first).to_have_text(re.compile(rf"^{total}\s€"))
        expect(phone.locator("main .entry")).to_have_count(count)
        assert phone.evaluate("document.documentElement.scrollWidth") == 320


def test_what_ends_soon_goes_first(phone):
    phone.goto("/vehiculos")
    phone.get_by_role("link", name="Passat").click()
    for name, days in (("Seguro", 200), ("ITV", 12)):
        phone.get_by_role("button", name=name).click()
        phone.get_by_label("Vence el").fill((figures.today() + timedelta(days=days)).isoformat())
        save_window(phone)
    phone.goto("/")
    expect(phone.get_by_role("listitem").first).to_contain_text("ITV de Passat: faltan 12 días")
    expect(phone.get_by_role("listitem").last).to_contain_text("200 días")
    phone.get_by_role("link", name="Ver Passat").click()
    expect(phone.get_by_role("heading", name="Ficha")).to_be_visible()


def test_the_phone_has_no_room(traveler):
    traveler.goto("/")
    traveler.get_by_role("link", name="Apuntar un gasto").click()
    traveler.get_by_role("link", name="Passat").click()
    traveler.get_by_role("link", name="Peaje").click()
    traveler.get_by_label("Importe en €").fill("6,40")
    traveler.evaluate("() => { IDBObjectStore.prototype.put = () => { throw new Error('Full'); }; }")
    traveler.get_by_role("button", name="Guardar gasto").click()
    expect(traveler.get_by_role("alert")).to_contain_text("No hemos podido guardarlo")
    expect(traveler.get_by_label("Importe en €")).to_have_value("6,40")


def test_the_first_time_needs_coverage(traveler):
    set_offline(traveler, True)
    traveler.evaluate("localStorage.clear()")
    traveler.goto("/")
    expect(traveler.get_by_role("heading", name="No podemos abrir la app")).to_be_visible()
    expect(traveler.get_by_text("La primera vez hace falta cobertura.")).to_be_visible()


def test_the_server_does_not_wait_for_a_huge_file(address):
    connection = http.client.HTTPConnection(address.removeprefix("http://"), timeout=START_SECONDS)
    connection.putrequest("POST", "/")
    connection.putheader("Content-Length", str(web.MAX_SERVER_BODY_BYTES))
    connection.endheaders()
    assert connection.getresponse().status == 413
    connection.close()
