"""Tests of the photos: what is sent to Claude and what is done with its answer."""

import io
import json

import pytest
from conftest import NAME, READ, Browser, ago

import forms
import pages
import reader
import web

PHOTO = reader.JPEG_START + b"photo"
pytestmark = pytest.mark.usefixtures("today")
FIELDS = {field: value for field, value in READ.items() if field != "doubtful"}


@pytest.fixture
def review(signed_in, car, claude):
    """Send photos, or fields kept in the phone, and return the page that asks if they are right."""
    claude.said["day"] = ago(0)

    def send(*photos, browser=signed_in, **fields):
        files = {"photos": [(io.BytesIO(photo), "foto.jpg") for photo in photos]} if photos else {}
        return browser.send(f"/apuntar/{car}/revisar", "/", form_id="one", **files, **fields)

    return send


def opened(answer):
    """Return the part of the page that is seen without opening the rest."""
    return answer.text.partition("<details>")[0]


def test_what_claude_reads_is_shown_and_not_saved(review, claude, garage, admin):
    answer = review(PHOTO, PHOTO)
    assert answer.status_code == 200
    assert "74,74\u00a0€" in answer.text
    assert "52,30 litros a 1,429" in answer.text
    assert "213.716 km" in answer.text
    assert "Revisa esto" not in answer.text
    assert 'name="amount"' not in opened(answer)
    assert garage.expenses(admin) == []
    [asked] = claude.asked
    images = [part for part in asked["messages"][0]["content"] if part["type"] == "image"]
    assert len(images) == 2
    assert asked["model"] == reader.MODEL
    assert "Diésel" in asked["messages"][0]["content"][-1]["text"]
    assert NAME not in json.dumps(asked)


def test_the_expense_is_saved_when_it_is_confirmed(review, signed_in, car, garage, admin):
    review(PHOTO)
    fields = {**FIELDS, "day": ago(0), "is_full": "on", "form_id": "one"}
    answer = signed_in.send(f"/apuntar/{car}/repostaje", **fields)
    assert answer.request.args["guardado"] == "one"
    [saved] = garage.expenses(admin)
    assert (saved["cents"], saved["km"]) == (7474, 213716)
    assert garage.vehicles(admin)[0]["last_km"] == 213716


@pytest.mark.parametrize(
    ("said", "field"),
    [
        ({"doubtful": ["place"]}, "place"),
        ({"km": ""}, "km"),
        ({"km": "mucho"}, "km"),
        ({"day": "19/01/2027"}, "day"),
        ({"day": "2099-01-01"}, "day"),
        ({"amount": ""}, "amount"),
        ({"amount": "80"}, "price"),
        ({"doubtful": ["kind"]}, "kind"),
        ({"kind": "seguro"}, "due"),
        ({"kind": "mantenimiento"}, "work"),
    ],
)
def test_only_what_is_not_clear_is_open(review, claude, said, field):
    claude.said.update(said)
    answer = review(PHOTO)
    assert "Revisa esto" in answer.text
    assert f'name="{field}"' in opened(answer)
    assert 'name="note"' not in opened(answer)


def test_kilometers_that_go_back_are_open(review, add):
    add(day=ago(5), km="300000")
    answer = review(PHOTO)
    assert "más kilómetros" in answer.text
    assert 'name="km"' in opened(answer)
    assert 'name="price"' not in opened(answer)


def test_other_kinds_only_need_the_amount_and_the_day(review, claude):
    claude.said.update(kind="peaje", units="", price="", km="")
    assert "Revisa esto" not in review(PHOTO).text


def test_what_the_photo_says_cannot_break_the_page(review, claude):
    claude.said.update(place="<script>alert(1)</script>", note="x" * 500)
    answer = review(PHOTO)
    assert "<script>alert" not in answer.text
    assert "x" * (forms.MAX_SHORT + 1) not in answer.text


@pytest.mark.parametrize("said", ["not json", "[]", '{"kind": "avión"}', '{"kind": ["repostaje"]}'])
def test_an_answer_that_does_not_follow_the_schema(review, claude, said):
    claude.said = said
    assert pages.NOT_READ in review(PHOTO).text


@pytest.mark.parametrize("doubtful", [None, "km", [["km"]]])
def test_strange_doubts_are_ignored(review, claude, doubtful):
    claude.said["doubtful"] = doubtful
    assert "Revisa esto" not in review(PHOTO).text


@pytest.mark.parametrize("reason", ["refusal", "max_tokens", "schema_enforcement_failed"])
def test_claude_stops_before_the_end(review, claude, reason):
    claude.stop_reason = reason
    assert pages.NOT_READ in review(PHOTO).text


@pytest.mark.parametrize("status", [401, 529])
def test_claude_does_not_work(review, claude, status, caplog):
    claude.status = status
    answer = review(PHOTO)
    assert answer.status_code == 200
    assert pages.NOT_READ in answer.text
    assert 'name="kind"' in opened(answer)
    assert "Photos not read" in caplog.text
    assert "fake key" not in caplog.text


@pytest.mark.parametrize("photos", [[b"<svg>"], [PHOTO, b"GIF89a"], [PHOTO] * (reader.MAX_PHOTOS + 1)])
def test_only_a_few_photos_are_sent(review, claude, photos):
    assert "No podemos abrir esas fotos." in review(*photos).text
    assert claude.asked == []


def test_there_is_a_limit_of_readings_for_each_one(review, claude):
    for _ in range(reader.READINGS_EACH_DAY):
        review(PHOTO)
    assert pages.TOO_MANY_READ in review(PHOTO).text
    assert len(claude.asked) == reader.READINGS_EACH_DAY


def test_nobody_reads_photos_for_the_vehicle_of_another(review, stranger, claude):
    assert review(PHOTO, browser=stranger).status_code == 404
    assert claude.asked == []


def test_the_photos_may_be_bigger_than_the_rest(review, signed_in, car):
    big = PHOTO + b"0" * 2 * web.MAX_BODY_BYTES
    assert review(big).status_code == 200
    assert review(PHOTO + b"0" * web.MAX_PHOTOS_BYTES).status_code == 413
    assert signed_in.send(f"/apuntar/{car}/peaje", note="0" * 2 * web.MAX_BODY_BYTES).status_code == 413


def test_without_a_key_the_expenses_are_written_by_hand(store, admin, claude):
    browser = Browser(web.create_app(store, "only for the tests"))
    browser.sign_in()
    browser.send("/vehiculos/nuevo", name="Passat", icon="berlina", color="rojo", fuel="Diésel")
    page = browser.get("/apuntar/1").text
    assert "Hacer o elegir fotos" not in page
    assert "Todavía no podemos leer fotos" in page
    assert "Anthropic" not in browser.get("/privacidad").text
    assert "Repostaje" in page
    answer = browser.send("/apuntar/1/revisar", "/", photos=(io.BytesIO(PHOTO), "foto.jpg"))
    assert pages.NO_READER in answer.text
    assert claude.asked == []


def test_what_the_phone_kept_is_reviewed(review, claude):
    kept = {**FIELDS, "day": ago(1), "note": "n" * 500}
    answer = review(**kept)
    assert "Revisa esto" not in answer.text
    assert "n" * 500 in answer.text
    # Whoever did not fill the tank had unchecked it.
    assert "checked" not in answer.text
    assert "checked" in review(**kept, is_full="on").text
    assert claude.asked == []


@pytest.mark.parametrize("fields", [{"amount": "mucho"}, {"day": "ayer"}, {"kind": "seguro", "due": "pronto"}, {}])
def test_what_the_phone_kept_may_be_wrong(review, fields):
    complete = {**FIELDS, "day": ago(1), **fields} if fields else {}
    answer = review(**complete)
    assert answer.status_code == 200
    assert "Revisa esto" in answer.text


def test_a_kind_that_does_not_exist(review):
    assert review(kind="avión").status_code == 404


def test_changing_the_kind_asks_again_before_saving(signed_in, car, garage, admin):
    fields = {"kind": "mantenimiento", "day": ago(0), "amount": "120", "form_id": "one"}
    answer = signed_in.send(f"/apuntar/{car}/repostaje", **fields)
    assert "Qué se ha hecho" in answer.text
    assert garage.expenses(admin) == []


def test_the_address_of_the_review_is_not_a_kind(signed_in, car):
    assert signed_in.get(f"/apuntar/{car}/revisar").status_code == 404
