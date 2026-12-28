"""Tests of the accounts, their sessions and their limits."""

import re
import sqlite3
from contextlib import closing

import pytest
from conftest import NAME, PASSWORD, Browser

import accounts
import passwords
from limits import MAX_REMEMBERED, WINDOW_MINUTES, Limiter
from store import (
    ACCESS_KEPT,
    INVITATION_LASTS,
    SESSION_LASTS,
    SESSION_UNUSED,
    TEMPORARY_LASTS,
    VISIT_INTERVAL,
    NameTaken,
    UnknownInvitation,
)

OTHER = "luis"
OTHER_PASSWORD = "cuatro nubes de verano"


def events(store):
    """Return the recorded accesses."""
    with closing(sqlite3.connect(store.path)) as db:
        return db.execute(
            "SELECT event, address, user_id FROM accesses ORDER BY id"
        ).fetchall()


def sign_up(browser, code, name=OTHER, password=OTHER_PASSWORD):
    return browser.send("/crear-cuenta", code=code, name=name, password=password)


@pytest.mark.parametrize("path", ["/", "/gastos", "/contrasena"])
def test_a_visitor_has_to_sign_in(browser, path):
    answer = browser.get(path)
    assert answer.request.path == "/entrar"


@pytest.mark.parametrize("path", ["/entrar", "/crear-cuenta", "/privacidad"])
def test_a_visitor_sees_the_public_pages(browser, path):
    assert browser.get(path).request.path == path


@pytest.mark.parametrize("path", ["/entrar", "/crear-cuenta"])
def test_who_has_signed_in_goes_to_the_start(signed_in, path):
    assert signed_in.get(path).request.path == "/"


@pytest.mark.parametrize("name", [NAME, f" {NAME.upper()} "])
def test_sign_in(browser, store, admin, name):
    assert browser.sign_in(name).request.path == "/"
    assert events(store) == [("entered", "127.0.0.1", admin)]


def test_the_cookie_is_protected(browser, admin):
    page = browser.client.get("/entrar", **browser.options)
    token = re.search(r'value="([^"]+)"', page.text)[1]
    data = {"csrf_token": token, "name": NAME, "password": PASSWORD}
    cookie = browser.client.post("/entrar", data=data, **browser.options).headers[
        "Set-Cookie"
    ]
    assert cookie.startswith("__Host-lleno=")
    for part in ("Secure", "HttpOnly", "SameSite=Lax", "Path=/", "Expires="):
        assert part in cookie
    assert "Domain" not in cookie


@pytest.mark.parametrize(
    ("name", "password"),
    [
        (NAME, "otra"),
        (NAME, ""),
        (NAME, "x" * 200),
        ("nadie", PASSWORD),
        ("", ""),
        ("' OR 1=1 --", "x"),
        ("ñ\0", "\0"),
    ],
)
def test_wrong_name_or_password(browser, admin, name, password):
    answer = browser.sign_in(name, password)
    assert answer.status_code == 401
    assert accounts.WRONG in answer.text


def test_what_was_typed_is_not_recorded(browser, store, admin, caplog):
    browser.sign_in("mi-clave-secreta", "otra-clave")
    browser.sign_in(NAME, "otra-clave")
    assert events(store) == [
        ("rejected", "127.0.0.1", None),
        ("rejected", "127.0.0.1", admin),
    ]
    assert "clave" not in caplog.text


def test_the_name_typed_is_shown_without_running_it(browser):
    answer = browser.sign_in('"><script>', "x")
    assert "<script>" not in answer.text


def test_a_form_without_a_field_is_refused(browser):
    assert browser.send("/entrar", name="ana").status_code == 400


def test_a_form_from_another_website_does_nothing(browser, admin):
    answer = browser.client.post(
        "/entrar", data={"name": NAME, "password": PASSWORD}, **browser.options
    )
    assert answer.status_code == 400
    assert "La página ha caducado" in answer.text
    assert browser.get("/").request.path == "/entrar"


def test_too_many_tries_with_an_account(app, browser, store, admin):
    for _ in range(accounts.MAX_TRIES):
        browser.sign_in(password="otra")
    answer = browser.sign_in()
    assert answer.status_code == 429
    assert accounts.TOO_MANY in answer.text
    assert events(store)[-1] == ("limited", "127.0.0.1", None)
    assert browser.sign_in("nadie").status_code == 401


@pytest.mark.parametrize(
    ("first", "last", "status"),
    [
        ("8.8.8.8", "8.8.8.8", 429),
        ("8.8.8.8", "8.8.4.4", 401),
        ("2a00:1450::1", "2a00:1450::2", 429),
        ("2a00:1450::1", "2a00:1450:0:1::1", 401),
        ("192.168.1.2", "192.168.1.2", 401),
        ("", "", 401),
    ],
)
def test_too_many_tries_from_an_address(app, monkeypatch, first, last, status):
    monkeypatch.setattr(accounts, "is_right", lambda password, password_hash: False)
    browser = Browser(app, first)
    for number in range(accounts.MAX_TRIES_BY_ADDRESS):
        assert browser.sign_in(f"nadie{number}").status_code == 401
    assert Browser(app, last).sign_in("otro").status_code == status


def test_too_many_tries_with_invitations(app):
    browser = Browser(app, "8.8.8.8")
    for _ in range(accounts.MAX_TRIES_BY_ADDRESS):
        assert sign_up(browser, "x").status_code == 422
    assert sign_up(browser, "x").status_code == 429


def test_the_limit_ends_after_a_while(monkeypatch):
    seconds = [0]
    monkeypatch.setattr("limits.time.monotonic", lambda: seconds[0])
    limiter = Limiter(1)
    assert limiter.allow("ana")
    seconds[0] = WINDOW_MINUTES * 60 - 1
    assert not limiter.allow("ana")
    seconds[0] += 1
    assert limiter.allow("ana")
    assert limiter.done.maxlen == MAX_REMEMBERED


def test_sign_out_makes_the_cookie_useless(app, signed_in):
    cookie = signed_in.client.get_cookie("__Host-lleno").value
    assert signed_in.post("/salir").request.path == "/entrar"
    thief = Browser(app)
    thief.client.set_cookie("__Host-lleno", cookie, secure=True)
    assert thief.get("/").request.path == "/entrar"


def test_answers_that_arrive_at_once_do_not_break_the_forms(signed_in):
    cookie = signed_in.client.get_cookie("__Host-lleno").value
    token = signed_in.get("/sesion").json["token"]
    # Another answer, asked before that one, arrives later with the previous cookie.
    signed_in.client.set_cookie("__Host-lleno", cookie, secure=True)
    headers = {**signed_in.options["headers"], "X-CSRFToken": token}
    options = {**signed_in.options, "headers": headers}
    answer = signed_in.client.post(
        "/sincronizar", json={"changes": [], "digest": None}, **options
    )
    assert answer.status_code == 200


def test_sign_in_again_closes_the_previous_session(signed_in, store):
    signed_in.send("/entrar", page="/contrasena", name=NAME, password=PASSWORD)
    with closing(sqlite3.connect(store.path)) as db:
        assert db.execute("SELECT count(*) FROM sessions").fetchone() == (1,)


@pytest.mark.parametrize(
    ("wait", "page"), [(SESSION_UNUSED - 1, "/"), (SESSION_UNUSED, "/entrar")]
)
def test_an_unused_session_ends(signed_in, clock, wait, page):
    clock.now += wait
    assert signed_in.get("/").request.path == page


def test_a_session_does_not_last_forever(signed_in, clock):
    start = clock.now
    while clock.now + SESSION_UNUSED - 1 < start + SESSION_LASTS:
        clock.now += SESSION_UNUSED - 1
        assert signed_in.get("/").request.path == "/"
    clock.now = start + SESSION_LASTS
    assert signed_in.get("/").request.path == "/entrar"


@pytest.mark.parametrize(
    ("wait", "saved"), [(VISIT_INTERVAL - 1, False), (VISIT_INTERVAL, True)]
)
def test_visits_are_not_written_all_the_time(store, admin, clock, wait, saved):
    token, start = store.open_session(admin), clock.now
    clock.now += wait
    store.session_user(token)
    assert (store.session_user(token)["seen_at"] > start) is saved


def test_old_sessions_are_forgotten(store, admin, clock):
    store.open_session(admin)
    clock.now += SESSION_UNUSED
    store.open_session(admin)
    with closing(sqlite3.connect(store.path)) as db:
        assert db.execute("SELECT count(*) FROM sessions").fetchone() == (1,)


def test_old_accesses_are_forgotten(store, clock):
    store.record_access("rejected", "8.8.8.8")
    clock.now += ACCESS_KEPT
    store.record_access("entered", "8.8.4.4")
    assert events(store) == [("entered", "8.8.4.4", None)]


def test_change_the_password(app, signed_in, admin, store):
    other = Browser(app)
    other.sign_in()
    answer = signed_in.send("/contrasena", current=PASSWORD, password=OTHER_PASSWORD)
    assert answer.request.path == "/"
    assert other.get("/").request.path == "/entrar"
    assert other.sign_in().status_code == 401
    assert other.sign_in(password=OTHER_PASSWORD).status_code == 200
    assert ("password", "127.0.0.1", admin) in events(store)


@pytest.mark.parametrize(
    ("current", "new", "problem"),
    [
        ("otra", OTHER_PASSWORD, accounts.WRONG_CURRENT),
        (PASSWORD, PASSWORD, accounts.SAME),
        (PASSWORD, "corta", "La contraseña es corta"),
    ],
)
def test_a_password_that_is_not_changed(signed_in, current, new, problem):
    answer = signed_in.send("/contrasena", current=current, password=new)
    assert answer.status_code == 422
    assert problem in answer.text
    assert OTHER_PASSWORD not in answer.text


def test_too_many_tries_to_change_the_password(signed_in):
    # Signing in has already been one.
    for _ in range(accounts.MAX_TRIES - 1):
        signed_in.send("/contrasena", current="otra", password=OTHER_PASSWORD)
    answer = signed_in.send("/contrasena", current=PASSWORD, password=OTHER_PASSWORD)
    assert answer.status_code == 429


def test_a_temporary_password_has_to_be_changed(browser, store):
    store.set_temporary_password(NAME, passwords.hash_password("temporary"))
    answer = browser.sign_in(password="temporary")
    assert answer.request.path == "/contrasena"
    assert "Tu contraseña es temporal" in answer.text
    assert browser.get("/").request.path == "/contrasena"
    assert browser.get("/privacidad").request.path == "/privacidad"
    answer = browser.send("/contrasena", current="temporary", password=PASSWORD)
    assert answer.request.path == "/"
    assert browser.get("/").request.path == "/"


@pytest.mark.parametrize(
    ("wait", "status"), [(TEMPORARY_LASTS - 1, 200), (TEMPORARY_LASTS, 401)]
)
def test_a_temporary_password_ends(browser, store, clock, wait, status):
    store.set_temporary_password(NAME, passwords.hash_password("temporary"))
    clock.now += wait
    answer = browser.sign_in(password="temporary")
    assert answer.status_code == status
    assert (accounts.EXPIRED in answer.text) is (status == 401)


def test_a_new_temporary_password_closes_the_sessions(signed_in, store, admin):
    assert not store.set_temporary_password(NAME, passwords.hash_password("temporary"))
    assert signed_in.get("/").request.path == "/entrar"
    assert store.user(NAME)["id"] == admin


def test_invite_and_sign_up(app, signed_in, store):
    page = signed_in.post("/invitar").text
    code = re.search(r'class="code">([^<]+)<', page)[1]
    guest = Browser(app)
    assert sign_up(guest, f" {code.upper().replace(' ', '-')} ").request.path == "/"
    assert [event for event, *_ in events(store)] == [
        "entered",
        "invited",
        "registered",
    ]
    assert guest.get("/sesion").json["user"]["is_admin"] is False
    assert guest.post("/invitar").status_code == 403
    assert accounts.NOT_INVITED in sign_up(Browser(app), code, name="eva").text


@pytest.mark.parametrize("code", ["", "x", "ñ", "0" * 20])
def test_nobody_signs_up_without_an_invitation(browser, store, admin, code):
    answer = sign_up(browser, code, name=NAME)
    assert answer.status_code == 422
    assert accounts.NOT_INVITED in answer.text
    assert events(store) == [("uninvited", "127.0.0.1", None)]


@pytest.mark.parametrize(
    ("wait", "valid"), [(INVITATION_LASTS - 1, True), (INVITATION_LASTS, False)]
)
def test_an_invitation_ends(store, clock, wait, valid):
    code = store.invite()
    clock.now += wait
    assert store.is_invited(code) is valid


def test_old_invitations_are_forgotten(store, clock):
    store.invite()
    clock.now += INVITATION_LASTS
    store.invite()
    with closing(sqlite3.connect(store.path)) as db:
        assert db.execute("SELECT count(*) FROM invitations").fetchone() == (1,)


@pytest.mark.parametrize(
    ("name", "password", "problem"),
    [
        (NAME, OTHER_PASSWORD, accounts.TAKEN),
        ("lu", OTHER_PASSWORD, passwords.NAME_ADVICE),
        ("l" * 31, OTHER_PASSWORD, passwords.NAME_ADVICE),
        ("luis pérez", OTHER_PASSWORD, passwords.NAME_ADVICE),
        ("luis\n", "corta", "La contraseña es corta"),
    ],
)
def test_a_mistake_does_not_spend_the_invitation(
    browser, store, admin, name, password, problem
):
    code = store.invite()
    answer = sign_up(browser, code, name, password)
    assert answer.status_code == 422
    assert problem in answer.text
    assert store.is_invited(code)


def test_two_people_with_the_same_invitation_at_once(browser, store, monkeypatch):
    code = store.invite()
    store.register(code, "eva", "hash")
    monkeypatch.setattr(store, "is_invited", lambda code: True)
    assert accounts.NOT_INVITED in sign_up(browser, code).text
    assert store.user(OTHER) is None


def test_the_store_refuses_what_the_pages_check(store):
    code = store.invite()
    store.register(code, "eva", "hash")
    with pytest.raises(UnknownInvitation):
        store.register(code, "luis", "hash")
    another = store.invite()
    with pytest.raises(NameTaken):
        store.register(another, "eva", "hash")


def test_the_database_has_no_secrets(store, admin):
    secrets = [PASSWORD, store.open_session(admin), store.invite()]
    with closing(sqlite3.connect(store.path)) as db:
        content = "\n".join(db.iterdump())
    assert not [secret for secret in secrets if secret in content]


def test_the_privacy_page_names_all_that_is_stored(app, store):
    """If this fails, update privacy.html and then this list."""
    with closing(sqlite3.connect(store.path)) as db:
        tables = {
            name
            for (name,) in db.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
    assert tables == {
        "users",
        "sessions",
        "invitations",
        "accesses",
        "vehicles",
        "expenses",
        "photos",
    }


def test_asking_only_for_the_headers_sends_no_form(client):
    assert client.head("/entrar", base_url="https://localhost").status_code == 200
