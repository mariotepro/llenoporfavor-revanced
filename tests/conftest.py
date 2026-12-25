"""App without a server, with a clock that the tests move."""

import re

import pytest

import passwords
import web
from store import Store

NAME = "ana"
PASSWORD = "caballo lento sin prisa"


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
def app(store):
    """Website without a server."""
    return web.create_app(store, "only for the tests")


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
    assert "Hola, ana" in browser.sign_in().text
    return browser
