"""Pages to sign in, create an account and change the password."""

from ipaddress import ip_address, ip_network

from flask import (
    Blueprint,
    abort,
    current_app,
    g,
    make_response,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_wtf.csrf import generate_csrf
from werkzeug.wrappers import Response

from limits import WINDOW_MINUTES, Limiter
from pages import APP, FOR_THE_APP
from passwords import (
    MAX_LENGTH,
    MIN_LENGTH,
    NAME,
    NAME_ADVICE,
    hash_password,
    is_right,
    problem_with,
)
from store import (
    ACCESS_KEPT,
    DAY,
    INVITATION_LASTS,
    SESSION_UNUSED,
    NameTaken,
    Store,
    UnknownInvitation,
)

# In the last minutes.
MAX_TRIES = 10
MAX_TRIES_BY_ADDRESS = 30
TOKEN = "token"
PASSWORD = "password"
SIGN_IN_PAGE = "sign_in.html"
SIGN_UP_PAGE = "sign_up.html"
PASSWORD_PAGE = "password.html"
HOME = "pages.home"
SIGN_IN = "accounts.sign_in"
PUBLIC = (
    "static",
    "manifest",
    "worker",
    APP,
    SIGN_IN,
    "accounts.sign_up",
    "accounts.privacy",
)
CHANGE_PASSWORD = "accounts.change_password"
ALLOWED_WITH_TEMPORARY = (*PUBLIC, CHANGE_PASSWORD, "accounts.sign_out")
WRONG = "El nombre o la contraseña no son correctos. Revísalos y vuelve a probar."
WRONG_CURRENT = "Tu contraseña actual no es esa. Escríbela otra vez."
SAME = "La contraseña nueva es igual que la actual. Elige otra."
EXPIRED = "Tu contraseña temporal ha caducado. Pide otra a quien te la dio."
TOO_MANY = (
    f"Ha habido demasiados intentos. Espera {WINDOW_MINUTES} minutos y vuelve a probar."
)
NOT_INVITED = "Esa invitación no vale: está mal escrita, ya se ha usado o ha caducado. Revísala o pide otra."
TAKEN = "Ya hay alguien con ese nombre. Elige otro."

accounts = Blueprint("accounts", __name__)


def store() -> Store:
    """Return the data of the app."""
    return current_app.config["STORE"]


@accounts.record_once
def prepare(state) -> None:
    """Give each app its own limits."""
    state.app.config.update(
        TRIES=Limiter(MAX_TRIES), TRIES_BY_ADDRESS=Limiter(MAX_TRIES_BY_ADDRESS)
    )


@accounts.before_app_request
def require_user() -> Response | None:
    """Show only the public pages to whoever has not signed in, or still has a temporary password."""
    g.user = store().session_user(session[TOKEN]) if TOKEN in session else None
    # Without an endpoint, the page does not exist and says so.
    if request.endpoint is None:
        return None
    if g.user is None:
        return None if request.endpoint in PUBLIC else send_to(SIGN_IN)
    if g.user["temporary_until"] and request.endpoint not in ALLOWED_WITH_TEMPORARY:
        return send_to(CHANGE_PASSWORD)
    return None


def send_to(page: str) -> Response:
    """Go to another page, or tell the app that it has to go there."""
    if request.endpoint in FOR_THE_APP:
        return make_response({"go_to": url_for(page)}, 401)
    return redirect(url_for(page))


def start_session(user_id: int) -> Response:
    """Open a session in this browser, forgetting any other one."""
    leave()
    session[TOKEN] = store().open_session(user_id)
    session.permanent = True
    # Every answer sends the cookie again. With the code already in it, those that arrive at once are all the same.
    generate_csrf()
    return redirect(url_for(HOME))


def leave() -> None:
    """Close the session of this browser."""
    if TOKEN in session:
        store().close_session(session[TOKEN])
    session.clear()


def record(event: str, user_id: int | None = None) -> None:
    """Write down an access. The name that was typed is left out, because it could be a password."""
    store().record_access(event, request.remote_addr or "", user_id)


def may_try(name: str | None = None) -> bool:
    """Tell whether an account, and the address it is used from, have not failed too many times."""
    config = current_app.config
    try:
        address = ip_address(request.remote_addr or "")
    except ValueError:
        address = None
    # Without the address of the person, everyone would share the limit of the proxy, so it does not count.
    if address and address.is_global:
        # Whoever has an IPv6 address has at least all those of its network.
        network = ip_network(
            (address, 64 if address.version == 6 else 32), strict=False
        )
        if not config["TRIES_BY_ADDRESS"].allow(str(network)):
            return False
    return name is None or config["TRIES"].allow(name)


def refuse(page: str, problem: str, status: int = 422) -> tuple[str, int]:
    """Show the form again with what is wrong. The passwords are never sent back."""
    return render_template(
        page, problem=problem, name=request.form.get("name", "")
    ), status


def typed_name() -> str:
    """Return the name of the form. Phones like to add capital letters and spaces."""
    return request.form["name"].strip().lower()


@accounts.app_context_processor
def rules() -> dict:
    """Let the pages say the same limits that the code applies."""
    return {
        "min_length": MIN_LENGTH,
        "max_length": MAX_LENGTH,
        "invitation_days": INVITATION_LASTS // DAY,
        "access_days": ACCESS_KEPT // DAY,
        "session_days": SESSION_UNUSED // DAY,
    }


@accounts.route("/entrar", methods=["GET", "POST"])
def sign_in() -> Response | str | tuple[str, int]:
    """Open a session."""
    if request.method != "POST":
        return redirect(url_for(HOME)) if g.user else render_template(SIGN_IN_PAGE)
    name, password = typed_name(), request.form[PASSWORD]
    if not may_try(name):
        record("limited")
        return refuse(SIGN_IN_PAGE, TOO_MANY, 429)
    user = store().user(name)
    if not is_right(password, user and user["password_hash"]):
        record("rejected", user and user["id"])
        return refuse(SIGN_IN_PAGE, WRONG, 401)
    if has_expired(user):
        record("expired", user["id"])
        return refuse(SIGN_IN_PAGE, EXPIRED, 401)
    record("entered", user["id"])
    return start_session(user["id"])


def has_expired(user: dict) -> bool:
    """Tell whether the user did not change the temporary password in time."""
    return (
        user["temporary_until"] is not None and user["temporary_until"] <= store().now()
    )


@accounts.post("/salir")
def sign_out() -> Response:
    """Close the session."""
    leave()
    return redirect(url_for(SIGN_IN))


@accounts.route("/crear-cuenta", methods=["GET", "POST"])
def sign_up() -> Response | str | tuple[str, int]:
    """Create an account with an invitation."""
    if request.method != "POST":
        return redirect(url_for(HOME)) if g.user else render_template(SIGN_UP_PAGE)
    # It is read aloud or copied from a message, so spaces and dashes may slip in.
    code = "".join(filter(str.isalnum, request.form["code"].lower()))
    name, password = typed_name(), request.form[PASSWORD]
    if not may_try():
        record("limited")
        return refuse(SIGN_UP_PAGE, TOO_MANY, 429)
    # First of all, so that nobody without an invitation learns which names exist.
    if not store().is_invited(code):
        record("uninvited")
        return refuse(SIGN_UP_PAGE, NOT_INVITED)
    problem = problem_with(password, name) if NAME.fullmatch(name) else NAME_ADVICE
    if problem:
        return refuse(SIGN_UP_PAGE, problem)
    try:
        user_id = store().register(code, name, hash_password(password))
    except UnknownInvitation:
        return refuse(SIGN_UP_PAGE, NOT_INVITED)
    except NameTaken:
        return refuse(SIGN_UP_PAGE, TAKEN)
    record("registered", user_id)
    return start_session(user_id)


@accounts.route("/contrasena", methods=["GET", "POST"])
def change_password() -> Response | str | tuple[str, int]:
    """Change the password, which closes the sessions of the other devices."""
    if request.method != "POST":
        return render_template(PASSWORD_PAGE)
    current, new = request.form["current"], request.form[PASSWORD]
    if not may_try(g.user["name"]):
        record("limited", g.user["id"])
        return refuse(PASSWORD_PAGE, TOO_MANY, 429)
    if not is_right(current, g.user["password_hash"]):
        record("rejected", g.user["id"])
        return refuse(PASSWORD_PAGE, WRONG_CURRENT)
    problem = SAME if new == current else problem_with(new, g.user["name"])
    if problem:
        return refuse(PASSWORD_PAGE, problem)
    store().change_password(g.user["id"], hash_password(new))
    record("password", g.user["id"])
    return start_session(g.user["id"])


@accounts.post("/invitar")
def invite() -> str:
    """Show a new invitation. It cannot be seen again."""
    if not g.user["is_admin"]:
        abort(403)
    code = store().invite()
    record("invited", g.user["id"])
    return render_template(
        "invitation.html",
        code=" ".join(code[i : i + 4] for i in range(0, len(code), 4)),
    )


@accounts.get("/privacidad")
def privacy() -> str:
    """Tell what the app stores."""
    return render_template("privacy.html")
