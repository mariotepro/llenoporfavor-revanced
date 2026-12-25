"""Tests of the pages, their headers and their errors."""

import json
import re
import runpy
from pathlib import Path

import pytest
import waitress
from flask import request

import web

ROOT = Path(__file__).parents[1]


@pytest.fixture
def app():
    """Website without a server."""
    return web.create_app()


@pytest.fixture
def client(app):
    """Browser without JavaScript nor styles."""
    return app.test_client()


def test_compose_installs_this_version():
    assert f"/llenoporfavor:{web.VERSION}\n" in (ROOT / "compose.yaml").read_text()


@pytest.mark.parametrize("path", ["/", "/no-existe", "/manifest.json", "/static/style.css"])
def test_every_answer_is_protected(client, path):
    headers = client.get(path).headers
    for name, value in web.SECURITY_HEADERS.items():
        assert headers[name] == value


@pytest.mark.parametrize(("path", "kept_out"), [("/", True), ("/no-existe", True), ("/static/style.css", False)])
def test_only_pages_are_kept_out_of_the_caches(client, path, kept_out):
    assert (client.get(path).headers["Cache-Control"] == "no-store") is kept_out


def test_static_files_change_address_with_their_content(client):
    page = client.get("/").text
    links = re.findall(r"/static/([\w.]+)\?v=(\w+)", page)
    assert links
    assert all(web.fingerprint(name) == version for name, version in links)


def test_the_icons_of_the_manifest_exist(client):
    manifest = json.loads(client.get("/manifest.json").data)
    assert manifest["icons"]
    for icon in manifest["icons"]:
        assert client.get(icon["src"]).mimetype == icon["type"]


def test_an_unknown_page_says_what_to_do(client):
    answer = client.get("/<script>alert(1)</script>")
    assert answer.status_code == 404
    assert "Esta página no existe" in answer.text
    assert "<script>" not in answer.text


def test_other_errors_have_a_page_too(client):
    answer = client.post("/")
    assert answer.status_code == 405
    assert web.OTHER_ERROR[0] in answer.text


@pytest.mark.parametrize(("size", "status"), [(web.MAX_BODY_BYTES, 200), (web.MAX_BODY_BYTES + 1, 413)])
def test_the_size_of_what_is_sent_has_a_limit(app, client, size, status):
    app.config["WTF_CSRF_ENABLED"] = False
    app.add_url_rule("/echo", view_func=lambda: str(len(request.get_data())), methods=["POST"])
    assert client.post("/echo", data=b"x" * size).status_code == status


def test_a_form_from_another_website_is_refused(app, client):
    app.secret_key = "only for this test"
    app.add_url_rule("/save", view_func=lambda: "Saved", methods=["POST"])
    answer = client.post("/save", data={"name": "value"})
    assert answer.status_code == 400
    assert "Saved" not in answer.text


def test_the_reason_of_a_failure_only_goes_to_the_log(app, client, caplog):
    app.add_url_rule("/fail", view_func=lambda: 1 / 0)
    answer = client.get("/fail")
    assert answer.status_code == 500
    assert "Algo ha fallado" in answer.text
    assert "division" not in answer.text
    assert "ZeroDivisionError" in caplog.text


def test_running_the_file_serves_the_website(monkeypatch):
    served = []
    monkeypatch.setattr(waitress, "serve", lambda app, **options: served.append(options))
    runpy.run_path(str(ROOT / "web.py"), run_name="__main__")
    assert served == [
        {"port": web.PORT, "threads": web.THREADS, "ident": None, "max_request_body_size": web.MAX_SERVER_BODY_BYTES}
    ]
