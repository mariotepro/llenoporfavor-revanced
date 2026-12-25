"""Pages of the vehicles and the expenses."""

import secrets
from datetime import date

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, url_for
from werkzeug.wrappers import Response

import figures
import forms
from forms import DUE, KINDS, UPKEEP, Mistake
from garage import Garage
from icons import COLORS, VEHICLES
from limits import Limiter
from reader import JPEG_START, MAX_PHOTOS, MINUTES_IN_DAY, READINGS_EACH_DAY, CannotRead, to_check

SOON_DAYS = 30
SHOWN_AT_START = 4
SHOWN_DUES = 3
EMPTY_PARTS = 3
YEAR_DAYS = 365
DUES = {"insurance_due": "Seguro", "inspection_due": "ITV"}
EXPENSES_PAGE = "pages.expenses"
VEHICLES_PAGE = "pages.vehicles"
VEHICLE_FORM = "vehicle_form.html"
EXPENSE_FORM = "expense_form.html"
REVIEW_PAGE = "pages.review"
NO_READER = "Todavía no podemos leer fotos. Escribe los datos."
NOT_PHOTOS = f"No podemos abrir esas fotos. Elige {MAX_PHOTOS} como mucho, o escribe los datos."
NOT_READ = "No hemos podido leer las fotos. Escribe los datos, o vuelve atrás y prueba otra vez."
TOO_MANY_READ = "Hoy ya has leído muchas fotos. Escribe los datos, o vuelve a probar mañana."

pages = Blueprint("pages", __name__)


def garage() -> Garage:
    """Return the vehicles and expenses of the app."""
    return current_app.config["GARAGE"]


def find(rows: list, wanted: int):
    """Return the row with that id. Those of other users are not in the list, so they do not exist."""
    return next((row for row in rows if row["id"] == wanted), None) or abort(404)


def my_vehicles() -> list[dict]:
    """Return the vehicles of whoever is asking."""
    return garage().vehicles(g.user["id"])


def my_expenses() -> list:
    """Return the expenses of whoever is asking."""
    return garage().expenses(g.user["id"])


def of_vehicles(expenses: list, ids: set[int]) -> list:
    """Return the expenses of some vehicles."""
    return [e for e in expenses if e["vehicle_id"] in ids]


def switched_on(vehicles: list[dict]) -> set[int]:
    """Return the vehicles of the address. Without any there would be nothing to see, so it means all of them."""
    mine = {v["id"] for v in vehicles}
    return mine & set(request.args.getlist("vehiculo", type=int)) or mine


def switches(vehicles: list[dict], on: set[int]) -> list[dict]:
    """Return each vehicle with what would be on after touching it."""
    return [{**v, "is_on": v["id"] in on, "after": in_address(vehicles, on ^ {v["id"]})} for v in vehicles]


def in_address(vehicles: list[dict], on: set[int]) -> list[int]:
    """Return the vehicles to write in an address, which are none when all are on."""
    return [] if len(on) == len(vehicles) else sorted(on)


def upkeep(expenses: list) -> list:
    """Return the work done, which is the history of the vehicles."""
    return [e for e in expenses if KINDS[e["kind"]][1] == UPKEEP]


def dues(vehicles: list[dict]) -> list[dict]:
    """Return what has to be renewed, the most urgent first."""
    found = [
        {"vehicle": vehicle, "name": name, "day": vehicle[field], "left": days_left(vehicle[field])}
        for vehicle in vehicles
        for field, name in DUES.items()
        if vehicle[field]
    ]
    return sorted(found, key=lambda due: due["left"])


def days_left(day: str) -> int:
    """Return how many days are left."""
    return (date.fromisoformat(day) - figures.today()).days


@pages.record_once
def add_tools(state) -> None:
    """Let the pages write numbers and days, and count the photos. The macros only see what is global."""
    config = state.app.config
    tools = {"figures": figures, "KINDS": KINDS, "SOON_DAYS": SOON_DAYS, "days_left": days_left}
    tools |= {"MAX_PHOTOS": MAX_PHOTOS, "can_read": config["READER"] is not None}
    state.app.jinja_env.globals.update(tools)
    config["READINGS"] = Limiter(READINGS_EACH_DAY, MINUTES_IN_DAY)


@pages.get("/")
def home() -> str:
    """Show the spending of the month, what is coming and the latest expenses."""
    vehicles, expenses = my_vehicles(), my_expenses()
    month = figures.today().isoformat()[:7]
    return render_template(
        "home.html",
        vehicles=vehicles,
        spent=figures.total(e for e in expenses if e["day"].startswith(month)),
        versus=figures.versus_last_month(expenses),
        chart=figures.chart(expenses),
        dues=dues(vehicles)[:SHOWN_DUES],
        latest=expenses[:SHOWN_AT_START],
    )


@pages.get("/gastos")
def expenses() -> str:
    """Show the expenses by month, all of them or those that match."""
    mine, wanted = my_vehicles(), request.args.get("q", "").strip()
    on = switched_on(mine)
    found = [e for e in of_vehicles(my_expenses(), on) if wanted.casefold() in words(e)]
    months = {}
    for expense in found:
        months.setdefault(expense["day"][:7], []).append(expense)
    return render_template(
        "expenses.html",
        switches=switches(mine, on),
        only=in_address(mine, on),
        wanted=wanted,
        found=found,
        months=months,
    )


def words(expense) -> str:
    """Return the text where an expense is searched."""
    fields = (KINDS[expense["kind"]][0], expense["work"], expense["place"], expense["note"], expense["vehicle"])
    return "\n".join(fields).casefold()


@pages.get("/estadisticas")
def statistics() -> str:
    """Show what the fuel, the work or the insurance have cost."""
    vehicles = my_vehicles()
    on = switched_on(vehicles)
    expenses = of_vehicles(my_expenses(), on)
    fills = [e for e in expenses if e["kind"] == "repostaje"]
    measured = [e for e in fills if e["hundredths"]]
    liters = sum(e["hundredths"] for e in measured)
    trips = [trip for v in vehicles for trip in figures.consumption(of_vehicles(fills, {v["id"]}))]
    receipts = [e for e in expenses if e["kind"] == "seguro"]
    return render_template(
        "statistics.html",
        switches=switches(vehicles, on),
        only=in_address(vehicles, on),
        topic=request.args.get("ver", "combustible"),
        fills=fills,
        chart=figures.chart(fills),
        per_100_km=figures.per_100_km(trips),
        # Cents for each hundredth of a liter are euros for each liter.
        liter=figures.show(round(figures.total(measured) * 1000 / liters), 3) if liters else None,
        work=upkeep(expenses),
        receipts=receipts,
        last_year=[e for e in receipts if days_left(e["day"]) > -YEAR_DAYS],
    )


@pages.get("/vehiculos")
def vehicles() -> str:
    """Show the vehicles."""
    mine = my_vehicles()
    return render_template("vehicles.html", vehicles=mine, first_due={v["id"]: dues([v])[:1] for v in mine})


@pages.get("/vehiculos/<int:vehicle_id>")
def vehicle(vehicle_id: int) -> str:
    """Show what is known of a vehicle."""
    chosen = find(my_vehicles(), vehicle_id)
    mine = of_vehicles(my_expenses(), {vehicle_id})
    return render_template("vehicle.html", vehicle=chosen, history=upkeep(mine), spent=figures.total(mine))


@pages.route("/vehiculos/nuevo", methods=["GET", "POST"])
def new_vehicle() -> Response | str | tuple[str, int]:
    """Add a vehicle."""
    if request.method != "POST":
        return vehicle_form({"icon": "utilitario", "color": "rojo", "fuel": "Gasolina"}, [])
    try:
        vehicle_id = garage().save_vehicle(g.user["id"], forms.vehicle(request.form))
    except Mistake as mistake:
        return vehicle_form(request.form, typed_parts(), str(mistake)), 422
    flash("Vehículo guardado.")
    return redirect(url_for("pages.vehicle", vehicle_id=vehicle_id))


@pages.route("/vehiculos/<int:vehicle_id>/cambiar", methods=["GET", "POST"])
def change_vehicle(vehicle_id: int) -> Response | str | tuple[str, int]:
    """Change the data of a vehicle."""
    chosen = find(my_vehicles(), vehicle_id)
    if request.method != "POST":
        km = "" if chosen["km"] is None else figures.show(chosen["km"])
        return vehicle_form({**chosen, "km": km}, chosen["parts"], vehicle=chosen)
    try:
        garage().save_vehicle(g.user["id"], forms.vehicle(request.form), vehicle_id)
    except Mistake as mistake:
        return vehicle_form(request.form, typed_parts(), str(mistake), chosen), 422
    flash("Cambios guardados.")
    return redirect(url_for("pages.vehicle", vehicle_id=vehicle_id))


def typed_parts() -> list[tuple[str, str]]:
    """Return the pairs of the form as they were written."""
    return list(zip(request.form.getlist("part"), request.form.getlist("detail"), strict=False))[: forms.MAX_PARTS]


def vehicle_form(values, parts: list, problem: str = "", vehicle: dict | None = None) -> str:
    """Show the form of a vehicle, with some empty places for more data."""
    return render_template(
        VEHICLE_FORM,
        values=values,
        parts=[*(pair for pair in parts if any(pair)), *[("", "")] * EMPTY_PARTS],
        problem=problem,
        vehicle=vehicle,
        icons=VEHICLES,
        colors=COLORS,
        fuels=forms.FUELS,
    )


@pages.post("/vehiculos/<int:vehicle_id>/borrar")
def delete_vehicle(vehicle_id: int) -> Response:
    """Delete a vehicle and its expenses."""
    find(my_vehicles(), vehicle_id)
    garage().delete_vehicle(g.user["id"], vehicle_id)
    flash("Vehículo borrado.")
    return redirect(url_for(VEHICLES_PAGE))


@pages.get("/apuntar")
def choose_vehicle() -> Response | str:
    """Ask which vehicle the expense is for."""
    mine = my_vehicles()
    return render_template("choose_vehicle.html", vehicles=mine) if mine else redirect(url_for("pages.new_vehicle"))


@pages.get("/apuntar/<int:vehicle_id>")
def choose_kind(vehicle_id: int) -> str:
    """Ask which kind of expense it is."""
    return render_template("choose_kind.html", vehicle=find(my_vehicles(), vehicle_id), form_id=new_form_id())


@pages.route("/apuntar/<int:vehicle_id>/<kind>", methods=["GET", "POST"])
def new_expense(vehicle_id: int, kind: str) -> Response | str | tuple[str, int]:
    """Add an expense."""
    chosen = find(my_vehicles(), vehicle_id)
    if kind not in KINDS:
        abort(404)
    if request.method != "POST":
        values = {"day": figures.today().isoformat(), "is_full": True, "form_id": new_form_id()}
        return expense_form(chosen, kind, values)
    if request.form.get("kind", kind) != kind:
        # The kind was wrong and the new one has other fields, so they have to be seen before saving.
        return review(vehicle_id)
    before = of_vehicles(my_expenses(), {vehicle_id})
    try:
        values, due = checked_expense(kind, before)
        form_id = forms.text(request.form, "form_id", "Formulario")
    except Mistake as mistake:
        return expense_form(chosen, kind, request.form, mistake), 422
    garage().add_expense(g.user["id"], vehicle_id, form_id, values)
    if due:
        garage().set_due(g.user["id"], vehicle_id, kind, due)
    flash(" ".join(["Gasto guardado.", *something_useful(values, before)]))
    # The phone keeps the expense until it sees here that it has been saved.
    return redirect(url_for(EXPENSES_PAGE, guardado=form_id))


def new_form_id() -> str:
    """Return a code that nobody has used."""
    return secrets.token_urlsafe(16)


@pages.post("/apuntar/<int:vehicle_id>/revisar")
def review(vehicle_id: int) -> str:
    """Show what the photos say, or what the phone kept without coverage, to be confirmed. It saves nothing."""
    chosen = find(my_vehicles(), vehicle_id)
    values = {"kind": "repostaje", **request.form.to_dict()}
    failure = ""
    if "photos" in request.files:
        # No photo shows it, and it is the usual.
        values["is_full"] = True
        try:
            values |= read_photos(chosen)
        except CannotRead as reason:
            failure = str(reason)
    if values["kind"] not in KINDS:
        abort(404)
    look, problem = to_check(values, of_vehicles(my_expenses(), {vehicle_id}))
    look |= {"kind"} if failure else set()
    return expense_form(chosen, values["kind"], values, Mistake(failure or problem), look=look)


def read_photos(vehicle: dict) -> dict:
    """Return what the photos of the form say."""
    reader = current_app.config["READER"]
    if reader is None:
        raise CannotRead(NO_READER)
    photos = [photo.read() for photo in request.files.getlist("photos")]
    if len(photos) > MAX_PHOTOS or not all(photo.startswith(JPEG_START) for photo in photos):
        raise CannotRead(NOT_PHOTOS)
    if not current_app.config["READINGS"].allow(str(g.user["id"])):
        raise CannotRead(TOO_MANY_READ)
    try:
        return reader.read(photos, vehicle)
    except CannotRead as reason:
        current_app.logger.warning("Photos not read: %s", reason)
        raise CannotRead(NOT_READ) from reason


class Doubt(Mistake):
    """Something that does not fit, but that the user may confirm."""


def checked_expense(kind: str, others: list) -> tuple[dict, str | None]:
    """Return the expense of the form and when it ends, asking once about what does not fit."""
    values, due = forms.expense(request.form, kind), forms.due_day(request.form, kind)
    doubt = forms.doubt(values, others)
    if doubt and request.form.get("confirmed") != doubt:
        raise Doubt(doubt)
    return values, due


def something_useful(values: dict, before: list) -> list[str]:
    """Return something that this expense tells, compared with the previous ones of the vehicle."""
    same = [e for e in before if e["kind"] == values["kind"] and e["work"].casefold() == values["work"].casefold()]
    last = max(same, key=lambda e: e["day"], default=None)
    if last is None or last["day"] > values["day"]:
        return []
    if values["kind"] == "repostaje":
        trips = figures.consumption([*before, values])
        is_new = trips != figures.consumption(before)
        return [f"Has gastado {figures.per_100_km(trips[-1:])} litros cada 100 km."] if is_new else []
    if KINDS[values["kind"]][1] == UPKEEP and values["km"] and last["km"] and values["km"] > last["km"]:
        return [f"El anterior fue hace {figures.show(values['km'] - last['km'])} km."]
    change = values["cents"] - last["cents"]
    if values["kind"] == "seguro" and change:
        return [f"Son {figures.euros(abs(change))} {'más' if change > 0 else 'menos'} que el recibo anterior."]
    return []


@pages.route("/gastos/<int:expense_id>", methods=["GET", "POST"])
def change_expense(expense_id: int) -> Response | str | tuple[str, int]:
    """Change an expense."""
    all_mine = my_expenses()
    saved = find(all_mine, expense_id)
    chosen = find(my_vehicles(), saved["vehicle_id"])
    if request.method != "POST":
        return expense_form(chosen, saved["kind"], forms.written(saved), saved=saved)
    others = [e for e in of_vehicles(all_mine, {saved["vehicle_id"]}) if e["id"] != expense_id]
    try:
        values, due = checked_expense(saved["kind"], others)
    except Mistake as mistake:
        return expense_form(chosen, saved["kind"], request.form, mistake, saved), 422
    garage().change_expense(g.user["id"], expense_id, values)
    if due:
        garage().set_due(g.user["id"], saved["vehicle_id"], saved["kind"], due)
    flash("Cambios guardados.")
    return redirect(url_for(EXPENSES_PAGE))


def expense_form(vehicle: dict, kind: str, values, mistake: Mistake | None = None, saved=None, look=None) -> str:
    """Show the form of an expense, or only the fields to look at with a summary of the rest."""
    return render_template(
        EXPENSE_FORM,
        vehicle=vehicle,
        kind=kind,
        name=KINDS[kind][0],
        group=KINDS[kind][1],
        has_due=KINDS[kind][1] == DUE,
        values=values,
        problem=str(mistake or ""),
        is_doubt=isinstance(mistake, Doubt),
        saved=saved,
        look=look,
    )


@pages.post("/gastos/<int:expense_id>/borrar")
def delete_expense(expense_id: int) -> Response:
    """Delete an expense."""
    find(my_expenses(), expense_id)
    garage().delete_expense(g.user["id"], expense_id)
    flash("Gasto borrado.")
    return redirect(url_for(EXPENSES_PAGE))
