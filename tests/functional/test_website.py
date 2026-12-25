"""Use cases in a browser, with the whole app running."""

import http.client
import os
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


@pytest.fixture(scope="module")
def address():
    """Start the app in a free port."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    process = subprocess.Popen([sys.executable, "-c", LAUNCH, str(port)], cwd=ROOT, env=os.environ)
    try:
        wait_until_open(port)
        yield f"http://127.0.0.1:{port}"
    finally:
        process.terminate()
        process.wait(timeout=START_SECONDS)


@pytest.fixture
def page(address):
    """Phone that fails the test if the browser blocks or misses something."""
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(base_url=address, viewport={"width": 320, "height": 640})
        problems = []
        page.on("console", lambda message: problems.append(message.text) if message.type == "error" else None)
        page.on("requestfailed", lambda request: problems.append(request.url))
        yield page
        browser.close()
    assert problems == []


def test_open_the_app(page):
    page.goto("/")
    expect(page.get_by_role("heading", name="Lleno, por favor")).to_be_visible()
    assert page.evaluate("document.querySelector('img').naturalWidth") > 0
    assert page.evaluate("getComputedStyle(document.body).backgroundColor") == "rgb(0, 0, 0)"
    assert page.evaluate("document.documentElement.scrollWidth") == 320


def test_the_server_does_not_wait_for_a_huge_file(address):
    connection = http.client.HTTPConnection(address.removeprefix("http://"), timeout=START_SECONDS)
    connection.putrequest("POST", "/")
    connection.putheader("Content-Length", str(web.MAX_SERVER_BODY_BYTES))
    connection.endheaders()
    assert connection.getresponse().status == 413
    connection.close()
