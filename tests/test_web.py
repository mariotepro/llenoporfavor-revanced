"""Tests of the pages, their headers and their errors."""

import json
import re
import runpy
from pathlib import Path

import pytest
import waitress
from flask import request

import accounts
import web

ROOT = Path(__file__).parents[1]


def test_compose_installs_this_version():
    assert f"/llenoporfavor:{web.VERSION}\n" in (ROOT / "compose.yaml").read_text()


@pytest.mark.parametrize(
    "path", ["/entrar", "/no-existe", "/manifest.json", "/static/style.css"]
)
def test_every_answer_is_protected(client, path):
    headers = client.get(path).headers
    for name, value in web.SECURITY_HEADERS.items():
        assert headers[name] == value


@pytest.mark.parametrize(
    ("path", "kept_out"),
    [("/entrar", True), ("/no-existe", True), ("/static/style.css", False)],
)
def test_only_pages_are_kept_out_of_the_caches(client, path, kept_out):
    assert (client.get(path).headers["Cache-Control"] == "no-store") is kept_out


def test_static_files_change_address_with_their_content(client):
    page = client.get("/entrar").text
    links = re.findall(r"/static/([\w.]+)\?v=(\w+)", page)
    assert links
    assert all(web.fingerprint(name) == version for name, version in links)


def test_the_font_is_not_asked_for_again(client):
    address = re.search(r'preload" href="([^"]+)"', client.get("/entrar").text)[1]
    assert (
        address.removeprefix("/static/")
        in (web.STATIC_FOLDER / "style.css").read_text()
    )
    assert "immutable" in client.get(address).headers["Cache-Control"]
    assert (
        "immutable"
        not in client.get("/static/doto.woff2?v=other").headers["Cache-Control"]
    )
    assert "immutable" not in client.get("/sw.js?v=1").headers["Cache-Control"]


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
    answer = client.post("/privacidad")
    assert answer.status_code == 405
    assert web.OTHER_ERROR[0] in answer.text


@pytest.mark.parametrize(
    ("size", "status"), [(web.MAX_BODY_BYTES, 200), (web.MAX_BODY_BYTES + 1, 413)]
)
def test_the_size_of_what_is_sent_has_a_limit(app, client, monkeypatch, size, status):
    app.config["WTF_CSRF_ENABLED"] = False
    monkeypatch.setattr(accounts, "PUBLIC", ("echo",))
    app.add_url_rule(
        "/echo",
        "echo",
        view_func=lambda: str(len(request.get_data())),
        methods=["POST"],
    )
    assert client.post("/echo", data=b"x" * size).status_code == status


def test_the_reason_of_a_failure_only_goes_to_the_log(app, client, monkeypatch, caplog):
    monkeypatch.setattr(accounts, "PUBLIC", ("fail",))
    app.add_url_rule("/fail", "fail", view_func=lambda: 1 / 0)
    answer = client.get("/fail")
    assert answer.status_code == 500
    assert "Algo ha fallado" in answer.text
    assert "division" not in answer.text
    assert "ZeroDivisionError" in caplog.text


def test_running_the_file_serves_the_website(monkeypatch, tmp_path):
    monkeypatch.setenv("LLENO_DB", str(tmp_path / "lleno.db"))
    monkeypatch.setenv("LLENO_KEY", "only for the tests")
    served = []
    monkeypatch.setattr(
        waitress, "serve", lambda app, **options: served.append(options)
    )
    runpy.run_path(str(ROOT / "web.py"), run_name="__main__")
    assert served == [
        {
            "port": web.PORT,
            "threads": web.THREADS,
            "ident": None,
            "max_request_body_size": web.MAX_SERVER_BODY_BYTES,
            "inbuf_overflow": web.MAX_SERVER_BODY_BYTES + 1,
            "trusted_proxy": "*",
            "trusted_proxy_count": 1,
            "trusted_proxy_headers": {"x-forwarded-for"},
        }
    ]


@pytest.mark.parametrize("missing", ["LLENO_DB", "LLENO_KEY"])
def test_the_app_does_not_start_without_its_settings(monkeypatch, tmp_path, missing):
    monkeypatch.setenv("LLENO_DB", str(tmp_path / "lleno.db"))
    monkeypatch.setenv("LLENO_KEY", "only for the tests")
    monkeypatch.delenv(missing)
    with pytest.raises(KeyError, match=missing):
        web.main()


def test_the_phones_know_when_the_files_change(app, signed_in):
    assert signed_in.get("/sesion").json["files"] == app.config["FILES_VERSION"]
    assert signed_in.get("/sw.js?v=1").mimetype == "text/javascript"


def test_the_worker_keeps_every_module(client):
    listed = re.search(r"MODULES = \[(.+?)\]", client.get("/sw.js").text, re.DOTALL)[1]
    modules = {path.stem for path in web.STATIC_FOLDER.glob("*.js")} - {"sw"}
    assert set(re.findall(r'"(\w+)"', listed)) == modules
