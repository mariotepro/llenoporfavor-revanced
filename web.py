"""Website of Lleno, por favor."""

import hashlib
import logging
from pathlib import Path

import waitress
from flask import Flask, render_template, url_for
from flask_wtf import CSRFProtect
from werkzeug.exceptions import HTTPException, InternalServerError, NotFound, RequestEntityTooLarge
from werkzeug.wrappers import Response

# A test checks that compose.yaml installs this same version.
VERSION = "0.1"
PORT = 8000
THREADS = 8
STATIC_FOLDER = Path(__file__).parent / "static"
# Without a limit, anyone could fill the memory. Photos will have their own limit.
MAX_BODY_BYTES = 64 * 1024
# The server reads the whole body before the app can explain that it is too big. From this size on it hangs up
# instead, before it needs the disk, which is read-only.
MAX_SERVER_BODY_BYTES = 512 * 1024
# Browsers only load what comes from the app itself.
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'none'; style-src 'self'; img-src 'self'; manifest-src 'self'; "
    "form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
    "Cross-Origin-Opener-Policy": "same-origin",
}
ERRORS = {
    NotFound.code: ("Esta página no existe", "Revisa la dirección o vuelve al inicio."),
    RequestEntityTooLarge.code: ("Has enviado demasiados datos", "Prueba con un archivo más pequeño."),
    InternalServerError.code: ("Algo ha fallado", "No es culpa tuya. Vuelve a probar dentro de un momento."),
}
OTHER_ERROR = ("No podemos abrir esta página", "Vuelve al inicio y prueba otra vez.")


def fingerprint(filename: str) -> str:
    """Return a code that changes with the content, because the proxies in front keep the old files."""
    return hashlib.sha256((STATIC_FOLDER / filename).read_bytes()).hexdigest()[:12]


def show_error(error: HTTPException) -> tuple[str, int]:
    """Explain the error in plain words. The technical reason only goes to the log."""
    code = error.code or InternalServerError.code
    title, advice = ERRORS.get(code, OTHER_ERROR)
    return render_template("error.html", title=title, advice=advice), code


def protect(response: Response) -> Response:
    """Add the security headers, and keep the pages out of every cache."""
    response.headers.update(SECURITY_HEADERS)
    if response.mimetype == "text/html":
        response.headers["Cache-Control"] = "no-store"
    return response


def create_app() -> Flask:
    """Create the website."""
    app = Flask(__name__)
    CSRFProtect(app)
    app.config["MAX_CONTENT_LENGTH"] = MAX_BODY_BYTES
    versions = {path.name: fingerprint(path.name) for path in STATIC_FOLDER.iterdir()}

    @app.template_global()
    def static_url(filename: str) -> str:
        return url_for("static", filename=filename, v=versions[filename])

    @app.get("/")
    def home() -> str:
        return render_template("home.html")

    @app.get("/manifest.json")
    def manifest() -> Response:
        return app.response_class(render_template("manifest.json"), mimetype="application/manifest+json")

    app.register_error_handler(HTTPException, show_error)
    app.after_request(protect)
    return app


def main() -> None:
    """Serve the website until the container stops."""
    logging.basicConfig(level=logging.INFO)
    waitress.serve(create_app(), port=PORT, threads=THREADS, ident=None, max_request_body_size=MAX_SERVER_BODY_BYTES)


if __name__ == "__main__":
    main()
