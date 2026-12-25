"""Use cases in a browser, with the whole app running."""

import http.client
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

import web

ROOT = Path(__file__).parents[2]
START_SECONDS = 10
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
def settings(tmp_path):
    """Settings of an app with its own database."""
    return {**os.environ, "LLENO_DB": str(tmp_path / "lleno.db"), "LLENO_KEY": "only for the tests"}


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


@pytest.fixture
def new_phone(browser, address):
    """Phones that fail the test if they block or miss something."""
    problems, contexts = [], []

    def create():
        contexts.append(browser.new_context(base_url=address, viewport={"width": 320, "height": 640}))
        page = contexts[-1].new_page()
        page.on("console", lambda message: problems.append(message.text) if message.type == "error" else None)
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
    phone.get_by_role("link", name="Tu cuenta").click()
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
    guest.get_by_role("link", name="Tu cuenta").click()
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
    page.get_by_role("radio", name="Berlina").check()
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
    phone.get_by_label("€ por litro").fill("1,429")
    phone.get_by_label("Kilómetros").fill("213.716")
    phone.get_by_role("button", name="Guardar gasto").click()
    expect(phone.get_by_role("status")).to_contain_text("Gasto guardado.")
    expect(phone.get_by_role("link", name="Repostaje")).to_contain_text("213.716 km")


def test_nothing_is_wider_than_the_phone(phone):
    for path in ("/", "/gastos", "/estadisticas", "/vehiculos", "/vehiculos/nuevo", "/cuenta"):
        phone.goto(path)
        assert phone.evaluate("document.documentElement.scrollWidth") == 320, path


def swipe(page, start, end):
    """Move a finger sideways."""
    page.evaluate(
        """([start, end]) => {
            const target = document.querySelector("main");
            const at = (x) => [new Touch({identifier: 1, target, clientX: x, clientY: 300})];
            const options = {bubbles: true};
            target.dispatchEvent(new TouchEvent("touchstart", {...options, touches: at(start)}));
            target.dispatchEvent(new TouchEvent("touchend", {...options, changedTouches: at(end)}));
        }""",
        [start, end],
    )


def test_swipe_between_sections_and_back(phone):
    phone.goto("/")
    swipe(phone, 50, 250)
    swipe(phone, 250, 200)
    expect(phone).to_have_url(re.compile("/$"))
    swipe(phone, 250, 50)
    expect(phone).to_have_url(re.compile("/gastos$"))
    swipe(phone, 50, 250)
    expect(phone).to_have_url(re.compile("/$"))
    phone.goto("/vehiculos/nuevo")
    swipe(phone, 50, 250)
    expect(phone).to_have_url(re.compile("/vehiculos$"))


def test_a_swipe_does_not_lose_what_was_written(phone):
    phone.goto("/vehiculos/nuevo")
    phone.get_by_label("Nombre").fill("Moto")
    swipe(phone, 50, 250)
    phone.wait_for_timeout(300)
    expect(phone).to_have_url(re.compile("/vehiculos/nuevo$"))


def test_without_coverage_the_app_explains_it(browser, address):
    context = browser.new_context(base_url=address)
    page = context.new_page()
    page.goto("/entrar")
    page.evaluate("navigator.serviceWorker.ready.then(() => null)")
    page.reload()
    context.set_offline(True)
    page.goto("/")
    expect(page.get_by_role("heading", name="No hay cobertura")).to_be_visible()
    assert page.evaluate("document.querySelector('img').naturalWidth") > 0
    context.close()


def test_the_server_does_not_wait_for_a_huge_file(address):
    connection = http.client.HTTPConnection(address.removeprefix("http://"), timeout=START_SECONDS)
    connection.putrequest("POST", "/")
    connection.putheader("Content-Length", str(web.MAX_SERVER_BODY_BYTES))
    connection.endheaders()
    assert connection.getresponse().status == 413
    connection.close()
