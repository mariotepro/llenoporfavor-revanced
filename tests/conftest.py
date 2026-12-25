"""App without a server, with a clock that the tests move."""

import json
import re
import threading
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import figures
import passwords
import web
from reader import Reader
from store import Store

NAME = "ana"
PASSWORD = "caballo lento sin prisa"
TODAY = date(2027, 3, 20)
CAR = {"name": "Passat", "icon": "berlina", "color": "rojo", "fuel": "Diésel"}
OTHER_PASSWORD = "cuatro nubes de verano"
READ = {
    "kind": "repostaje",
    "day": "2026-01-19",
    "amount": "74,74",
    "units": "52,30",
    "price": "1,429",
    "km": "213716",
    "work": "",
    "due": "",
    "place": "Gasolinera de ejemplo",
    "note": "",
    "doubtful": [],
}


class Claude:
    """Server that answers like the one of Claude, with what each test wants."""

    def __init__(self):
        self.said, self.stop_reason, self.status, self.asked = dict(READ), "end_turn", 200, []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                outer.asked.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                answer = json.dumps(outer.answer()).encode()
                self.send_response(outer.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(answer)))
                self.end_headers()
                self.wfile.write(answer)

            def log_message(self, *_args):
                """Keep the output of the tests clean."""

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.address = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, args=[0.01], daemon=True).start()

    def answer(self):
        text = self.said if isinstance(self.said, str) else json.dumps(self.said)
        return {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": "fake",
            "content": [{"type": "thinking", "thinking": "", "signature": "x"}, {"type": "text", "text": text}],
            "stop_reason": self.stop_reason,
            "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1},
        }


class Clock:
    """Time that only goes on when a test says so."""

    def __init__(self):
        self.now = 1_800_000_000

    def __call__(self):
        return self.now


class Browser:
    """Person without JavaScript, who sends the forms with their hidden code."""

    def __init__(self, app, address="127.0.0.1"):
        self.client = app.test_client()
        self.options = {"base_url": "https://localhost", "environ_base": {"REMOTE_ADDR": address}}
        self.options["headers"] = {"Referer": "https://localhost/"}

    def get(self, path):
        return self.client.get(path, follow_redirects=True, **self.options)

    def send(self, path, page=None, **fields):
        found = re.search(r'name="csrf_token" value="([^"]+)"', self.get(page or path).text)
        data = {"csrf_token": found[1] if found else "", **fields}
        return self.client.post(path, data=data, follow_redirects=True, **self.options)

    def sign_in(self, name=NAME, password=PASSWORD):
        return self.send("/entrar", name=name, password=password)


@pytest.fixture
def clock():
    """Time of the store."""
    return Clock()


@pytest.fixture
def store(tmp_path, clock):
    """Empty database."""
    return Store(str(tmp_path / "lleno.db"), clock)


@pytest.fixture
def claude(monkeypatch):
    """Claude that never leaves this computer."""
    fake = Claude()
    monkeypatch.setenv("ANTHROPIC_BASE_URL", fake.address)
    yield fake
    fake.server.shutdown()
    fake.server.server_close()


@pytest.fixture
def app(store, claude):
    """Website without a server."""
    return web.create_app(store, "only for the tests", Reader("fake key"))


@pytest.fixture
def client(app):
    """Browser of a visitor."""
    return app.test_client()


@pytest.fixture
def admin(store):
    """Admin who has already chosen a password. Returns the id."""
    store.set_temporary_password(NAME, passwords.hash_password("temporary"))
    user_id = store.user(NAME)["id"]
    store.change_password(user_id, passwords.hash_password(PASSWORD))
    return user_id


@pytest.fixture
def browser(app):
    """Browser of someone who has not signed in."""
    return Browser(app)


@pytest.fixture
def signed_in(browser, admin):
    """Browser where the admin has signed in."""
    assert browser.sign_in().request.path == "/"
    return browser


def ago(days):
    return (TODAY - timedelta(days)).isoformat()


@pytest.fixture
def today(monkeypatch):
    """Always the same day."""
    monkeypatch.setattr(figures, "today", lambda: TODAY)


@pytest.fixture
def garage(app):
    """Vehicles and expenses of the app."""
    return app.config["GARAGE"]


@pytest.fixture
def car(signed_in, garage, admin):
    """Id of a vehicle of the admin."""
    answer = signed_in.send("/vehiculos/nuevo", **CAR)
    assert "Vehículo guardado." in answer.text
    return garage.vehicles(admin)[0]["id"]


@pytest.fixture
def add(signed_in, car):
    """Add an expense to the vehicle."""

    def send(kind="repostaje", **fields):
        path = f"/apuntar/{car}/{kind}"
        form_id = re.search(r'name="form_id" value="([^"]+)"', signed_in.get(path).text)[1]
        return signed_in.send(path, **{"form_id": form_id, "day": ago(0), "amount": "10", **fields})

    return send


@pytest.fixture
def stranger(app, store):
    """Browser of another user."""
    store.register(store.invite(), "luis", passwords.hash_password(OTHER_PASSWORD))
    browser = Browser(app)
    browser.sign_in("luis", OTHER_PASSWORD)
    return browser
