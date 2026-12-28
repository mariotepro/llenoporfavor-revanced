"""Vehicles and expenses. Every question names the user, so that nobody reads or changes what is not theirs.

The phones keep a copy and may change it without coverage. Each change brings the versions that it may replace. If the
server has another one, somebody changed the same from another phone and nothing is overwritten.
"""

import json
import sqlite3

from store import DAY, Store

SCHEMA = """
CREATE TABLE IF NOT EXISTS vehicles (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    icon TEXT NOT NULL,
    color TEXT NOT NULL,
    plate TEXT NOT NULL,
    fuel TEXT NOT NULL,
    km INTEGER,  -- Written by hand. The expenses may have a higher one
    inspection_due TEXT,
    insurance_due TEXT,
    insurer TEXT NOT NULL,
    policy TEXT NOT NULL,
    parts TEXT NOT NULL,  -- JSON list of pairs, such as the oil and its type
    notes TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS vehicles_by_user ON vehicles (user_id);
CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY,
    vehicle_id INTEGER NOT NULL REFERENCES vehicles (id) ON DELETE CASCADE,
    form_id TEXT NOT NULL,  -- Code made up by the phone
    kind TEXT NOT NULL,
    day TEXT NOT NULL,
    cents INTEGER NOT NULL,
    km INTEGER,
    hundredths INTEGER,  -- Of a liter
    price INTEGER,  -- Thousandths of a euro for each liter
    is_full INTEGER NOT NULL,
    work TEXT NOT NULL,
    place TEXT NOT NULL,
    note TEXT NOT NULL,
    UNIQUE (vehicle_id, form_id)
);
CREATE TABLE IF NOT EXISTS photos (
    user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    code TEXT NOT NULL,  -- Made up by the phone. The expenses and the vehicles say which ones are theirs
    data BLOB NOT NULL,
    was_used INTEGER NOT NULL DEFAULT 0,  -- Some expense or vehicle has had it
    added_at INTEGER NOT NULL,
    PRIMARY KEY (user_id, code)
);
-- Version 0.2 had a kind for electric charges. Nothing could show them now.
UPDATE expenses SET kind = 'otro' WHERE kind = 'recarga';
"""
# The first versions did not have them.
NEW_COLUMNS = {
    "vehicles": {
        "code": "TEXT NOT NULL DEFAULT ''",
        "version": "TEXT NOT NULL DEFAULT '1'",
        # Version 0.6 did not have it. What was paid before that day was paid by another owner.
        "bought_on": "TEXT",
        # Version 0.13 did not have it. It is the code of a photo, or nothing.
        "photo": "TEXT NOT NULL DEFAULT ''",
    },
    "expenses": {
        "version": "TEXT NOT NULL DEFAULT '1'",
        # Version 0.5 did not have it. It is a JSON list of codes.
        "photos": "TEXT NOT NULL DEFAULT '[]'",
    },
}
GIVE_CODES = "UPDATE vehicles SET code = lower(hex(randomblob(16))) WHERE code = ''"
VEHICLES = """
SELECT code, version, name, icon, color, plate, fuel, km, inspection_due, insurance_due, insurer, policy, parts, notes,
    bought_on, photo
FROM vehicles WHERE user_id = ? ORDER BY id
"""
EXPENSES = """
SELECT form_id AS code, expenses.version, vehicles.code AS vehicle, kind, day, cents, expenses.km, hundredths, price,
    is_full, work, place, note, photos
FROM expenses JOIN vehicles ON vehicles.id = vehicle_id WHERE user_id = ? ORDER BY expenses.id
"""
FIND = {
    "vehicle": "SELECT id, version, bought_on, photo, (SELECT count(*) FROM expenses WHERE vehicle_id = vehicles.id) AS expenses "
    "FROM vehicles WHERE user_id = ? AND code = ?",
    "expense": "SELECT expenses.id, expenses.version FROM expenses JOIN vehicles ON vehicles.id = vehicle_id "
    "WHERE user_id = ? AND form_id = ?",
}
DELETE = {"vehicle": "DELETE FROM vehicles WHERE id = ?", "expense": "DELETE FROM expenses WHERE id = ?"}
ADD = {
    "vehicle": """
INSERT INTO vehicles (
    user_id, code, version, name, icon, color, plate, fuel, km, inspection_due, insurance_due, insurer, policy, parts,
    notes, bought_on, photo
) VALUES (
    :user_id, :code, :version, :name, :icon, :color, :plate, :fuel, :km, :inspection_due, :insurance_due, :insurer,
    :policy, :parts, :notes, :bought_on, :photo
)
""",
    "expense": """
INSERT INTO expenses (
    vehicle_id, form_id, version, kind, day, cents, km, hundredths, price, is_full, work, place, note, photos
) SELECT
    id, :code, :version, :kind, :day, :cents, :km, :hundredths, :price, :is_full, :work, :place, :note, coalesce(:photos, '[]')
FROM vehicles WHERE code = :vehicle AND user_id = :user_id
""",
}
CHANGE = {
    "vehicle": """
UPDATE vehicles SET
    version = :version, name = :name, icon = :icon, color = :color, plate = :plate, fuel = :fuel, km = :km,
    inspection_due = :inspection_due, insurance_due = :insurance_due, insurer = :insurer, policy = :policy,
    parts = :parts, notes = :notes, bought_on = :bought_on, photo = :photo
WHERE id = :id
""",
    "expense": """
UPDATE expenses SET
    version = :version, kind = :kind, day = :day, cents = :cents, km = :km, hundredths = :hundredths, price = :price,
    is_full = :is_full, work = :work, place = :place, note = :note,
    photos = coalesce(:photos, photos)
WHERE id = :id
""",
}
USED_PHOTOS = """
SELECT value FROM expenses JOIN vehicles ON vehicles.id = vehicle_id, json_each(expenses.photos) WHERE user_id = :user_id
UNION ALL SELECT photo FROM vehicles WHERE user_id = :user_id
"""
MARK_PHOTOS = f"UPDATE photos SET was_used = 1 WHERE user_id = :user_id AND code IN ({USED_PHOTOS})"
# A photo may arrive before its expense or its vehicle, so the new ones wait for a while.
FORGET_PHOTOS = f"""
DELETE FROM photos WHERE user_id = :user_id AND (was_used OR added_at <= :long_ago) AND code NOT IN ({USED_PHOTOS})
"""
PHOTO_WAITS = 30 * DAY
# About one gigabyte for each user, so that nobody fills the disk of the others.
MAX_PHOTOS_OF_USER = 2000
# Version of what is not in the server.
NOTHING = ""


class Garage:
    """Vehicles and expenses of all the users."""

    def __init__(self, store: Store):
        """Add to the database the tables and columns that are missing."""
        self.connect, self.now = store.connect, store.now
        with self.connect() as db:
            db.executescript(SCHEMA)
            for table, columns in NEW_COLUMNS.items():
                known = {column["name"] for column in db.execute(f"PRAGMA table_info({table})")}
                for name, kind in columns.items():
                    if name not in known:
                        db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
            db.execute(GIVE_CODES)

    def everything(self, user_id: int) -> dict[str, list[dict]]:
        """Return the vehicles and the expenses of a user, in the order they were added."""
        with self.connect() as db:
            # Both from the same moment.
            db.execute("BEGIN")
            vehicles = db.execute(VEHICLES, (user_id,)).fetchall()
            expenses = db.execute(EXPENSES, (user_id,)).fetchall()
        return {
            "vehicles": [{**row, "parts": json.loads(row["parts"])} for row in vehicles],
            "expenses": [
                {**row, "is_full": bool(row["is_full"]), "photos": json.loads(row["photos"])} for row in expenses
            ],
        }

    def add_photo(self, user_id: int, code: str, data: bytes) -> bool:
        """Save a photo, or return False if the user has too many. The phone may send the same one again."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            count = db.execute(
                "SELECT count(*) FROM photos WHERE user_id = ? AND code != ?", (user_id, code)
            ).fetchone()[0]
            if count >= MAX_PHOTOS_OF_USER:
                return False
            db.execute(
                "INSERT OR IGNORE INTO photos (user_id, code, data, added_at) VALUES (?, ?, ?, ?)",
                (user_id, code, data, self.now()),
            )
        return True

    def photo(self, user_id: int, code: str) -> bytes | None:
        """Return a photo of a user."""
        with self.connect() as db:
            found = db.execute("SELECT data FROM photos WHERE user_id = ? AND code = ?", (user_id, code)).fetchone()
        return found["data"] if found else None

    def apply(self, user_id: int, change: dict) -> bool:
        """Save a change of a user, or return False if it would overwrite or lose something it does not know."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            owner = {"user_id": user_id, "long_ago": self.now() - PHOTO_WAITS}
            # Before the change, which may take a photo out of its expense.
            db.execute(MARK_PHOTOS, owner)
            is_saved = save(db, user_id, change)
            db.execute(FORGET_PHOTOS, owner)
        return is_saved


def save(db: sqlite3.Connection, user_id: int, change: dict) -> bool:
    """Save a change inside a transaction."""
    kind, value = change["type"], change["value"]
    current = db.execute(FIND[kind], (user_id, change["code"])).fetchone()
    version = current["version"] if current else NOTHING
    # The phone sends it again when it could not hear the answer.
    if version == (NOTHING if value is None else change["version"]):
        return True
    if version not in change["bases"]:
        return False
    if value is None:
        return delete(db, kind, dict(current), change)
    row = {**value, "user_id": user_id, "code": change["code"], "version": change["version"]}
    if kind == "vehicle":
        row["parts"] = json.dumps(value["parts"])
        row.setdefault("bought_on", current["bought_on"] if current else None)
        row.setdefault("photo", current["photo"] if current else "")
    elif value["photos"] is not None:
        row["photos"] = json.dumps(value["photos"])
    if current:
        db.execute(CHANGE[kind], {**row, "id": current["id"]})
        return True
    # The vehicle of an expense may have been deleted from another phone.
    return db.execute(ADD[kind], row).rowcount == 1


def delete(db: sqlite3.Connection, kind: str, current: dict, change: dict) -> bool:
    """Delete something, unless it is a vehicle with expenses that the phone has not seen."""
    if kind == "vehicle" and current["expenses"] != change["expenses"]:
        return False
    db.execute(DELETE[kind], (current["id"],))
    return True
