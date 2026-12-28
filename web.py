"""Website of Lleno, por favor."""

import hashlib
import io
import logging
import os
from pathlib import Path

import waitress
from flask import Flask, Request, render_template, request, url_for
from flask_wtf import CSRFProtect
from flask_wtf.csrf import CSRFError
from werkzeug.exceptions import (
    HTTPException,
    InternalServerError,
    NotFound,
    RequestEntityTooLarge,
)
from werkzeug.wrappers import Response

from accounts import accounts
from garage import Garage
from icons import ART, symbol
from pages import PHOTO_PAGE, READ_PAGE, SYNC_PAGE, pages
from reader import Reader
from store import SESSION_LASTS, Store

# A test checks that compose.yaml installs this same version.
VERSION = "0.12"
PORT = 8000
THREADS = 8
STATIC_FOLDER = Path(__file__).parent / "static"
# Without a limit, anyone could fill the memory. Only the photos and the changes of a phone need more.
MAX_BODY_BYTES = 64 * 1024
MAX_PHOTOS_BYTES = 3 * 1024 * 1024
MAX_BYTES = {
    READ_PAGE: MAX_PHOTOS_BYTES,
    PHOTO_PAGE: 600 * 1024,
    SYNC_PAGE: 1024 * 1024,
}
# The server reads the whole body before the app can explain that it is too big. From this size on it hangs up instead.
MAX_SERVER_BODY_BYTES = MAX_PHOTOS_BYTES + MAX_BODY_BYTES
# Browsers only load what comes from the app itself.
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; "
    "connect-src 'self'; img-src 'self' blob:; manifest-src 'self'; "
    "form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
    "Cross-Origin-Opener-Policy": "same-origin",
}
ERRORS = {
    NotFound.code: ("Esta página no existe", "Revisa la dirección o vuelve al inicio."),
    RequestEntityTooLarge.code: (
        "Has enviado demasiados datos",
        "Prueba con un archivo más pequeño.",
    ),
    InternalServerError.code: (
        "Algo ha fallado",
        "No es culpa tuya. Vuelve a probar dentro de un momento.",
    ),
}
OLD_FORM = (
    "La página ha caducado",
    "No hemos guardado nada. Vuelve al inicio y prueba otra vez.",
)
OTHER_ERROR = ("No podemos abrir esta página", "Vuelve al inicio y prueba otra vez.")


def fingerprint(filename: str) -> str:
    """Return a code that changes with the content, because the proxies in front keep the old files."""
    return hashlib.sha256((STATIC_FOLDER / filename).read_bytes()).hexdigest()[:12]


def show_error(error: HTTPException) -> tuple[str, int]:
    """Explain the error in plain words. The technical reason only goes to the log."""
    code = error.code or InternalServerError.code
    title, advice = (
        OLD_FORM if isinstance(error, CSRFError) else ERRORS.get(code, OTHER_ERROR)
    )
    return render_template("error.html", title=title, advice=advice), code


def protect(response: Response) -> Response:
    """Add the security headers, and keep the pages out of every cache."""
    response.headers.update(SECURITY_HEADERS)
    if response.mimetype in ("text/html", "application/json"):
        response.headers["Cache-Control"] = "no-store"
    elif request.endpoint == "static" and request.args.get("v") == fingerprint(
        request.view_args["filename"]
    ):
        # Asking again for the font on each page would show the numbers late. A new version has another address.
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    return response


class InMemory(Request):
    """Request that keeps the photos in memory, because the disk is read-only."""

    def _get_file_stream(self, *_args, **_kwargs) -> io.BytesIO:
        return io.BytesIO()


def limit_body() -> None:
    """Accept more where photos or many changes are sent."""
    request.max_content_length = MAX_BYTES.get(request.endpoint, MAX_BODY_BYTES)


def create_app(store: Store, secret_key: str, reader: Reader | None = None) -> Flask:
    """Create the website on top of the data. The key signs the cookies. Without a reader there are no photos."""
    app = Flask(__name__)
    app.request_class = InMemory
    # The kinds of expense and of vehicle are shown in the order they are written.
    app.jinja_env.policies["json.dumps_kwargs"] = {"sort_keys": False}
    app.config.update(
        STORE=store,
        GARAGE=Garage(store),
        READER=reader,
        SECRET_KEY=secret_key,
        # The prefix makes browsers reject the cookies that other websites of the same domain could set.
        SESSION_COOKIE_NAME="__Host-lleno",
        SESSION_COOKIE_SECURE=True,
        SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=SESSION_LASTS,
        # The form tokens last as long as the session, so a page left open keeps working.
        WTF_CSRF_TIME_LIMIT=None,
    )
    # Before anything reads the form.
    app.before_request(limit_body)
    # First, so that a form from another website does not even reach the accounts.
    CSRFProtect(app)
    app.register_blueprint(accounts)
    app.register_blueprint(pages)
    app.add_template_global([symbol(name) for name in ART], "symbols")
    versions = {path.name: fingerprint(path.name) for path in STATIC_FOLDER.iterdir()}
    # When anything that the phones keep may change, they download it again.
    kept = "".join([VERSION, str(reader is not None), *sorted(versions.values())])
    files_version = hashlib.sha256(kept.encode()).hexdigest()[:12]
    app.config["FILES_VERSION"] = files_version
    app.config["VERSION"] = VERSION

    @app.template_global()
    def static_url(filename: str) -> str:
        return url_for("static", filename=filename, v=versions[filename])

    @app.get("/manifest.json")
    def manifest() -> Response:
        return app.response_class(
            render_template("manifest.json"), mimetype="application/manifest+json"
        )

    @app.get("/sw.js")
    def worker() -> Response:
        # It has to be outside the static folder to watch over the whole app.
        return app.send_static_file("sw.js")

    app.register_error_handler(HTTPException, show_error)
    app.after_request(protect)
    return app


def main() -> None:
    """Serve the website until the container stops."""
    logging.basicConfig(level=logging.INFO)
    claude_key = os.environ.get("ANTHROPIC_API_KEY")
    reader = Reader(claude_key) if claude_key else None
    waitress.serve(
        create_app(Store(os.environ["LLENO_DB"]), os.environ["LLENO_KEY"], reader),
        port=PORT,
        threads=THREADS,
        ident=None,
        max_request_body_size=MAX_SERVER_BODY_BYTES,
        # From this size on it would use the disk, which is read-only.
        inbuf_overflow=MAX_SERVER_BODY_BYTES + 1,
        # The last address is the one that the proxy has seen. The previous ones are written by anyone.
        trusted_proxy="*",
        trusted_proxy_count=1,
        trusted_proxy_headers={"x-forwarded-for"},
    )


if __name__ == "__main__":
    main()
