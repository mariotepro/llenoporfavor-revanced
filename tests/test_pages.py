"""Tests of what the phones send and receive."""

import json
import sqlite3

import pytest
from conftest import CAR, JPEG, TOLL, ago, changed

import pages
from garage import Garage
from store import Store

pytestmark = pytest.mark.usefixtures("today")
SAVED, CONFLICT, WRONG = ["saved"], ["conflict"], ["wrong"]


@pytest.fixture
def toll(signed_in, car):
    """Code of an expense of the vehicle."""
    assert signed_in.change(changed("expense", "toll", TOLL))["results"] == SAVED
    return "toll"


def test_the_app_is_the_same_for_everybody(signed_in, stranger):
    page = signed_in.get("/").text
    assert page == stranger.get("/gastos/anything").text == signed_in.get("/app").text
    catalog = json.loads(page.partition('id="catalog">')[2].partition("</script>")[0])
    assert next(iter(catalog["kinds"])) == "repostaje"
    assert catalog["limits"]["parts"] == 40


@pytest.mark.parametrize("path", ["/sesion", "/sincronizar", "/leer", "/fotos/one"])
def test_the_app_is_told_where_to_sign_in(app, browser, admin, path):
    app.config["WTF_CSRF_ENABLED"] = False
    ask = browser.client.get if path == "/sesion" else browser.client.post
    answer = ask(path, **browser.options)
    assert (answer.status_code, answer.json) == (401, {"go_to": "/entrar"})


def test_the_app_is_told_to_change_a_temporary_password(signed_in, store, admin):
    with store.connect() as db:
        db.execute("UPDATE users SET temporary_until = 2000000000")
    answer = signed_in.get("/sesion")
    assert (answer.status_code, answer.json) == (401, {"go_to": "/contrasena"})


def test_who_is_asking(signed_in, admin):
    assert signed_in.get("/sesion").json["user"] == {"id": admin, "name": "ana", "is_admin": True}


def test_a_change_from_another_website_does_nothing(signed_in, garage, admin):
    data = {"changes": [changed("vehicle", "car", CAR)]}
    assert signed_in.client.post("/sincronizar", json=data, **signed_in.options).status_code == 400
    assert garage.everything(admin)["vehicles"] == []


def test_save_change_and_delete(signed_in, car, toll):
    data = signed_in.change()["data"]
    assert data["vehicles"] == [{**CAR, "code": car, "version": "one"}]
    assert data["expenses"] == [{**TOLL, "code": toll, "version": "one"}]
    new_car, new_toll = {**CAR, "name": "Golf"}, {**TOLL, "cents": 700, "is_full": False}
    answer = signed_in.change(
        changed("vehicle", car, new_car, "two", ["one"]), changed("expense", toll, new_toll, "two", ["one"])
    )
    assert answer["results"] == SAVED * 2
    assert answer["data"]["vehicles"] == [{**new_car, "code": car, "version": "two"}]
    assert answer["data"]["expenses"] == [{**new_toll, "code": toll, "version": "two"}]
    assert signed_in.change(changed("expense", toll, None, "three", ["two"]))["data"]["expenses"] == []
    answer = signed_in.change(changed("vehicle", car, None, "three", ["two"], expenses=0))
    assert (answer["results"], answer["data"]["vehicles"]) == (SAVED, [])


def test_the_data_are_only_sent_when_they_change(signed_in, car):
    first = signed_in.change()
    assert signed_in.change(digest=first["digest"])["data"] is None
    assert signed_in.change(changed("expense", "x", TOLL), digest=first["digest"])["data"]


@pytest.mark.parametrize("kind", ["vehicle", "expense"])
def test_sending_the_same_twice_saves_it_once(signed_in, car, kind):
    value = CAR if kind == "vehicle" else TOLL
    change = changed(kind, "same", value)
    assert signed_in.change(change)["results"] == SAVED
    again = signed_in.change(change)
    assert again["results"] == SAVED
    assert [one["code"] for one in again["data"][f"{kind}s"]].count("same") == 1
    delete = changed(kind, "same", None, "two", ["one"], expenses=0)
    assert signed_in.change(delete, delete)["results"] == SAVED * 2


def test_a_change_may_follow_one_whose_answer_got_lost(signed_in, car, toll):
    change = changed("expense", toll, {**TOLL, "cents": 1}, "three", ["zero", "one", "two"])
    assert signed_in.change(change)["results"] == SAVED


@pytest.mark.parametrize("value", [{**TOLL, "cents": 1}, None])
def test_nothing_is_overwritten_when_another_phone_changed_it(signed_in, car, toll, value):
    signed_in.change(changed("expense", toll, {**TOLL, "cents": 700}, "other", ["one"]))
    answer = signed_in.change(changed("expense", toll, value, "mine", ["one"]))
    assert answer["results"] == CONFLICT
    assert answer["data"]["expenses"][0]["cents"] == 700


def test_what_another_phone_deleted_does_not_come_back_alone(signed_in, car, toll):
    signed_in.change(changed("expense", toll, None, "other", ["one"]))
    change = changed("expense", toll, TOLL, "mine", ["one"])
    assert signed_in.change(change)["results"] == CONFLICT
    assert signed_in.change({**change, "bases": [""]})["results"] == SAVED


def test_an_expense_needs_its_vehicle(signed_in, car):
    assert signed_in.change(changed("expense", "x", {**TOLL, "vehicle": "gone"}))["results"] == CONFLICT


def test_a_vehicle_is_not_deleted_with_expenses_that_the_phone_has_not_seen(signed_in, car, toll):
    delete = changed("vehicle", car, None, "two", ["one"], expenses=0)
    assert signed_in.change(delete)["results"] == CONFLICT
    answer = signed_in.change({**delete, "expenses": 1})
    assert (answer["results"], answer["data"]) == (SAVED, {"vehicles": [], "expenses": []})


@pytest.mark.parametrize(
    "wrong",
    [
        "change",
        {},
        changed("user", "x", CAR),
        changed("vehicle", "", CAR),
        changed("vehicle", "x" * 41, CAR),
        changed("vehicle", "x", CAR, version=""),
        changed("vehicle", "x", CAR, bases=["x"] * 101),
        {**changed("vehicle", "x", CAR), "bases": "x"},
        changed("vehicle", "x", "car"),
        changed("vehicle", "x", {}),
        changed("expense", "x", {**TOLL, "cents": -1}),
    ],
)
def test_a_wrong_change_does_not_stop_the_others(signed_in, wrong):
    answer = signed_in.change(wrong, changed("vehicle", "car", CAR))
    assert answer["results"] == WRONG + SAVED
    assert len(answer["data"]["vehicles"]) == 1


@pytest.mark.parametrize("sent", [[], {}, {"changes": {}}, {"changes": [{}] * (pages.MAX_CHANGES + 1)}])
def test_something_that_is_not_a_list_of_changes(signed_in, sent):
    assert signed_in.post("/sincronizar", json=sent).status_code == 400


def test_the_biggest_changes_fit_in_one_time(signed_in):
    huge = {**CAR, "notes": "€" * 2000, "parts": [["€" * 80, "€" * 80]] * 40}
    changes = [changed("vehicle", f"{i}", huge) for i in range(pages.MAX_CHANGES)]
    assert signed_in.change(*changes)["results"] == SAVED * pages.MAX_CHANGES


def test_nobody_reaches_what_is_not_theirs(signed_in, stranger, car, toll):
    before = signed_in.change()["data"]
    assert stranger.change()["data"] == {"vehicles": [], "expenses": []}
    answer = stranger.change(
        changed("vehicle", car, {**CAR, "name": "Robado"}, "bad", ["one"]),
        changed("vehicle", car, None, "bad", ["one"], expenses=1),
        changed("expense", toll, {**TOLL, "place": "Suyo"}, "bad", ["one"]),
        changed("expense", toll, None, "bad", ["one"]),
        changed("expense", "new", TOLL),
    )
    # What does not exist for them may be deleted again, which does nothing.
    assert answer["results"] == ["conflict", "saved", "conflict", "saved", "conflict"]
    assert signed_in.change()["data"] == before


def test_two_people_may_use_the_same_codes(signed_in, stranger, car, toll):
    answer = stranger.change(changed("vehicle", car, {**CAR, "name": "Moto"}), changed("expense", toll, TOLL))
    assert answer["results"] == SAVED * 2
    assert [v["name"] for v in signed_in.change()["data"]["vehicles"]] == ["Passat"]


OLD_SCHEMA = """
CREATE TABLE vehicles (
    id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE, name TEXT NOT NULL,
    icon TEXT NOT NULL, color TEXT NOT NULL, plate TEXT NOT NULL, fuel TEXT NOT NULL, km INTEGER, inspection_due TEXT,
    insurance_due TEXT, insurer TEXT NOT NULL, policy TEXT NOT NULL, parts TEXT NOT NULL, notes TEXT NOT NULL
);
CREATE TABLE expenses (
    id INTEGER PRIMARY KEY, vehicle_id INTEGER NOT NULL REFERENCES vehicles (id) ON DELETE CASCADE,
    form_id TEXT NOT NULL, kind TEXT NOT NULL, day TEXT NOT NULL, cents INTEGER NOT NULL, km INTEGER,
    hundredths INTEGER, price INTEGER, is_full INTEGER NOT NULL, work TEXT NOT NULL, place TEXT NOT NULL,
    note TEXT NOT NULL, UNIQUE (vehicle_id, form_id)
);
INSERT INTO vehicles VALUES
    (1, 1, 'Passat', 'berlina', 'rojo', '', 'Diésel', 212000, NULL, NULL, '', '', '[["Aceite", "5W-30"]]', ''),
    (2, 1, 'Moto', 'viaje', 'azul', '', 'Gasolina', NULL, NULL, NULL, '', '', '[]', '');
INSERT INTO expenses VALUES
    (1, 1, 'a', 'recarga', '2027-01-01', 900, NULL, NULL, NULL, 0, '', '', ''),
    (2, 1, 'b', 'repostaje', '2027-01-02', 7474, 213716, 5230, 1429, 1, '', '', '');
"""


def test_the_data_of_version_0_2_are_kept(tmp_path):
    path = str(tmp_path / "old.db")
    store = Store(path)
    store.set_temporary_password("ana", "hash")
    db = sqlite3.connect(path)
    db.executescript(OLD_SCHEMA)
    db.close()
    data = Garage(store).everything(1)
    assert [v["name"] for v in data["vehicles"]] == ["Passat", "Moto"]
    assert data["vehicles"][0]["parts"] == [["Aceite", "5W-30"]]
    assert data["vehicles"][0]["bought_on"] is None
    car, moto = (v["code"] for v in data["vehicles"])
    assert len({car, moto, ""}) == 3
    assert [(e["vehicle"], e["kind"], e["cents"]) for e in data["expenses"]] == [
        (car, "otro", 900),
        (car, "repostaje", 7474),
    ]
    # Starting again does not give them other codes.
    garage = Garage(store)
    assert garage.everything(1) == data
    assert garage.apply(1, changed("vehicle", car, {**CAR, "name": "Golf"}, "new", ["1"]))
    assert garage.apply(1, changed("expense", "b", {**TOLL, "vehicle": car, "day": ago(0)}, "new", ["1"]))


def test_an_old_phone_does_not_delete_the_day_of_purchase(signed_in, car):
    def bought():
        return signed_in.change()["data"]["vehicles"][0]["bought_on"]

    old = {field: value for field, value in CAR.items() if field != "bought_on"}
    known = signed_in.change()["data"]["vehicles"][0]["version"]
    assert (
        signed_in.change(changed("vehicle", car, {**CAR, "bought_on": "2024-03-01"}, "2", [known]))["results"] == SAVED
    )
    assert signed_in.change(changed("vehicle", car, old, "3", ["2"]))["results"] == SAVED
    assert bought() == "2024-03-01"
    assert signed_in.change(changed("vehicle", car, CAR, "4", ["3"]))["results"] == SAVED
    assert bought() is None
    assert signed_in.change(changed("vehicle", "older", old))["results"] == SAVED


WITH_PHOTO = {**TOLL, "photos": ["one"]}


@pytest.fixture
def with_photo(signed_in, car):
    """Code of an expense with a photo."""
    assert signed_in.post("/fotos/one", data=JPEG).json == {"saved": True}
    assert signed_in.change(changed("expense", "toll", WITH_PHOTO))["results"] == SAVED
    return "toll"


def test_a_photo_that_arrives_after_its_expense_leaves_with_it(signed_in, car):
    assert signed_in.change(changed("expense", "toll", WITH_PHOTO))["results"] == SAVED
    assert signed_in.post("/fotos/one", data=JPEG).json == {"saved": True}
    version = signed_in.change()["data"]["expenses"][0]["version"]
    assert signed_in.change(changed("expense", "toll", None, "gone", [version]))["results"] == SAVED
    assert signed_in.get("/fotos/one").status_code == 404


def test_only_the_owner_sees_a_photo(signed_in, stranger, with_photo):
    answer = signed_in.get("/fotos/one")
    assert (answer.data, answer.mimetype, answer.headers["Cache-Control"]) == (JPEG, "image/jpeg", "no-store")
    assert signed_in.change()["data"]["expenses"][0]["photos"] == ["one"]
    assert stranger.get("/fotos/one").status_code == 404
    # Knowing the code of another person is not enough to delete or replace the photo.
    stranger.change(changed("vehicle", "car", CAR), changed("expense", "toll", WITH_PHOTO))
    stranger.change(changed("expense", "toll", None, "two", ["one"]))
    assert stranger.post("/fotos/one", data=JPEG + b"other").json == {"saved": True}
    assert signed_in.get("/fotos/one").data == JPEG


@pytest.mark.parametrize(
    "change",
    [
        changed("expense", "toll", TOLL, "two", ["one"]),
        changed("expense", "toll", None, "two", ["one"]),
        changed("vehicle", "car", None, "two", ["one"], expenses=1),
    ],
)
def test_a_photo_is_deleted_with_its_expense(signed_in, with_photo, change):
    assert signed_in.change(change)["results"] == SAVED
    assert signed_in.get("/fotos/one").status_code == 404


def test_an_old_version_of_the_app_keeps_the_photos(signed_in, with_photo):
    old = {field: value for field, value in TOLL.items() if field != "photos"}
    change = changed("expense", "toll", {**old, "cents": 1}, "two", ["one"])
    [saved] = signed_in.change(change, changed("expense", "new", old))["data"]["expenses"][:1]
    assert (saved["cents"], saved["photos"]) == (1, ["one"])
    assert signed_in.get("/fotos/one").data == JPEG


def test_the_photo_of_a_vehicle_leaves_with_it(signed_in, stranger, car):
    def change(value, version, base):
        return signed_in.change(changed("vehicle", car, value, version, [base]))["results"]

    def photo():
        return signed_in.change()["data"]["vehicles"][0]["photo"]

    old = {field: value for field, value in CAR.items() if field != "photo"}
    known = signed_in.change()["data"]["vehicles"][0]["version"]
    for code in ("one", "two"):
        assert signed_in.post(f"/fotos/{code}", data=JPEG).json == {"saved": True}
    assert change({**CAR, "photo": "one"}, "2", known) == SAVED
    assert signed_in.get("/fotos/one").data == JPEG
    assert stranger.get("/fotos/one").status_code == 404
    # A phone with an old version of the app does not know that there is a photo.
    assert change(old, "3", "2") == SAVED
    assert photo() == "one"
    assert change({**CAR, "photo": "two"}, "4", "3") == SAVED
    assert signed_in.get("/fotos/one").status_code == 404
    gone = changed("vehicle", car, None, "5", ["4"], expenses=0)
    assert signed_in.change(gone)["results"] == SAVED
    assert signed_in.get("/fotos/two").status_code == 404


def test_a_photo_waits_for_its_expense_but_not_forever(signed_in, car, clock):
    signed_in.post("/fotos/one", data=JPEG)
    signed_in.change(changed("expense", "toll", TOLL))
    assert signed_in.get("/fotos/one").data == JPEG
    clock.now += 30 * 24 * 60 * 60
    signed_in.change(changed("expense", "other", TOLL))
    assert signed_in.get("/fotos/one").status_code == 404


@pytest.mark.parametrize(("code", "data"), [("one", b"<svg>"), ("one", b""), ("x" * 41, JPEG)])
def test_what_is_not_a_photo_is_not_saved(signed_in, code, data):
    assert signed_in.post(f"/fotos/{code}", data=data).json == {"saved": False}
    assert signed_in.get(f"/fotos/{code}").status_code == 404


def test_a_huge_photo_is_not_saved(signed_in):
    assert signed_in.post("/fotos/one", data=JPEG + b"x" * 600 * 1024).status_code == 413


def test_nobody_fills_the_disk(signed_in, stranger, monkeypatch):
    monkeypatch.setattr("garage.MAX_PHOTOS_OF_USER", 1)
    answers = [signed_in.post(f"/fotos/{code}", data=JPEG).json["saved"] for code in ("one", "two", "one")]
    assert answers == [True, False, True]
    assert stranger.post("/fotos/one", data=JPEG).json == {"saved": True}
