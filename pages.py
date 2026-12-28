"""What the phones ask for: the empty app, which draws everything from its own copy, and the changes of the data."""

import hashlib
import json

from flask import Blueprint, abort, current_app, g, jsonify, render_template, request
from flask_wtf.csrf import generate_csrf
from werkzeug.wrappers import Response

import records
from garage import Garage
from icons import COLORS, VEHICLES
from limits import Limiter
from reader import JPEG_START, MAX_PHOTOS, MINUTES_IN_DAY, READINGS_EACH_DAY, CannotRead

READ_PAGE = "pages.read"
SYNC_PAGE = "pages.synchronize"
PHOTO_PAGE = "pages.add_photo"
APP = "pages.app"
# These answer with data, so nobody would see a page to sign in.
FOR_THE_APP = ("pages.session_data", SYNC_PAGE, READ_PAGE, PHOTO_PAGE, "pages.photo")
# The phone sends the rest in the next one.
MAX_CHANGES = 20
MAX_BASES = 100
NO_READER = "Todavía no podemos leer fotos. Escribe los datos."
NOT_PHOTOS = (
    f"No podemos abrir esas fotos. Elige {MAX_PHOTOS} como mucho, o escribe los datos."
)
NOT_READ = "No hemos podido leer las fotos. Escribe los datos, o prueba otra vez."
TOO_MANY_READ = (
    "Hoy ya has leído muchas fotos. Escribe los datos, o vuelve a probar mañana."
)
SAVED, CONFLICT, WRONG = "saved", "conflict", "wrong"

pages = Blueprint("pages", __name__)


def garage() -> Garage:
    """Return the vehicles and expenses of the app."""
    return current_app.config["GARAGE"]


@pages.record_once
def prepare(state) -> None:
    """Count the photos of each app, and let the pages say whether it reads them."""
    state.app.add_template_global(state.app.config["READER"] is not None, "can_read")
    state.app.config["READINGS"] = Limiter(READINGS_EACH_DAY, MINUTES_IN_DAY)


@pages.get("/app")
@pages.get("/", endpoint="home")
@pages.get("/gastos", endpoint="expenses")
@pages.get("/gastos/<code>", endpoint="expense")
@pages.get("/estadisticas", endpoint="statistics")
@pages.get("/vehiculos", endpoint="vehicles")
@pages.get("/vehiculos/<code>", endpoint="vehicle")
@pages.get("/vehiculos/<code>/cambiar", endpoint="change_vehicle")
@pages.get("/apuntar", endpoint="choose_vehicle")
@pages.get("/apuntar/<code>", endpoint="choose_kind")
@pages.get("/apuntar/<code>/<kind>", endpoint="new_expense")
@pages.get("/revisar/<code>", endpoint="review")
@pages.get("/diferencias", endpoint="conflicts")
@pages.get("/acerca", endpoint="about")
def app(**_) -> str:
    """Return the app without any data, because the phones keep this page for when there is no coverage."""
    catalog = {
        # The phone keeps it with the rest of the page, so it shows the version that it is really using.
        "version": current_app.config["VERSION"],
        "kinds": records.KINDS,
        "fuels": records.FUELS,
        "limits": records.LIMITS,
        "days": [records.FIRST_DAY, records.LAST_DAY],
        "vehicles": VEHICLES,
        "colors": COLORS,
        "photos": MAX_PHOTOS,
        "changes": MAX_CHANGES,
        "reads": current_app.config["READER"] is not None,
    }
    return render_template("app.html", catalog=catalog)


@pages.get("/sesion")
def session_data() -> Response:
    """Return who is asking, and the code that the changes have to bring."""
    user = {
        "id": g.user["id"],
        "name": g.user["name"],
        "is_admin": bool(g.user["is_admin"]),
    }
    return jsonify(
        user=user, token=generate_csrf(), files=current_app.config["FILES_VERSION"]
    )


@pages.post("/sincronizar")
def synchronize() -> Response:
    """Save the changes of a phone, each on its own, and return all the data if the phone does not have them."""
    sent = request.get_json()
    if (
        not isinstance(sent, dict)
        or not isinstance(sent.get("changes"), list)
        or len(sent["changes"]) > MAX_CHANGES
    ):
        abort(400)
    results = [result_of(change) for change in sent["changes"]]
    data = garage().everything(g.user["id"])
    digest = hashlib.sha256(json.dumps(data).encode()).hexdigest()
    return jsonify(
        results=results,
        digest=digest,
        data=None if digest == sent.get("digest") else data,
    )


def result_of(change) -> str:
    """Save a change and tell how it went."""
    try:
        checked = checked_change(change)
    except records.Wrong as reason:
        current_app.logger.warning("Change refused: %s", reason)
        return WRONG
    return SAVED if garage().apply(g.user["id"], checked) else CONFLICT


def checked_change(change) -> dict:
    """Return a change that can be saved."""
    if not isinstance(change, dict):
        raise records.Wrong("change")
    kind = records.option(change, "type", ("vehicle", "expense"))
    bases, value = change.get("bases"), change.get("value")
    if not isinstance(bases, list) or len(bases) > MAX_BASES:
        raise records.Wrong("bases")
    if value is not None and not isinstance(value, dict):
        raise records.Wrong("value")
    checked = {
        "type": kind,
        "code": records.text(change, "code", "code"),
        "version": records.text(change, "version", "code"),
        "bases": bases,
        "expenses": change.get("expenses"),
        "value": None if value is None else getattr(records, kind)(value),
    }
    if not checked["code"] or not checked["version"]:
        raise records.Wrong("code")
    return checked


@pages.post("/fotos/<code>")
def add_photo(code: str) -> Response:
    """Save a photo that an expense is going to have, and tell whether it is saved."""
    data = request.get_data()
    is_right = data.startswith(JPEG_START) and len(code) <= records.LIMITS["code"]
    return jsonify(saved=is_right and garage().add_photo(g.user["id"], code, data))


@pages.get("/fotos/<code>")
def photo(code: str) -> Response:
    """Return a photo to its owner."""
    data = garage().photo(g.user["id"], code)
    if data is None:
        abort(404)
    return current_app.response_class(
        data, mimetype="image/jpeg", headers={"Cache-Control": "no-store"}
    )


@pages.post("/leer")
def read() -> Response:
    """Return what some photos say. It saves nothing."""
    try:
        return jsonify(values=read_photos(request.form))
    except CannotRead as reason:
        return jsonify(problem=str(reason))


def read_photos(form) -> dict:
    """Return what the photos of the form say."""
    reader = current_app.config["READER"]
    if reader is None:
        raise CannotRead(NO_READER)
    photos = [photo.read() for photo in request.files.getlist("photos")]
    if not 0 < len(photos) <= MAX_PHOTOS or not all(
        photo.startswith(JPEG_START) for photo in photos
    ):
        raise CannotRead(NOT_PHOTOS)
    if not current_app.config["READINGS"].allow(str(g.user["id"])):
        raise CannotRead(TOO_MANY_READ)
    # They only help to read better, so strange ones do no harm.
    fuel, km = form.get("fuel", ""), form.get("km", "")
    try:
        return reader.read(
            photos, fuel if fuel in records.FUELS else "", km if km.isdecimal() else ""
        )
    except CannotRead as reason:
        current_app.logger.warning("Photos not read: %s", reason)
        raise CannotRead(NOT_READ) from reason
