"""Vehicles and expenses. Every question names the user, so that nobody reads or changes what is not theirs."""

import json
import sqlite3

from store import Store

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
    form_id TEXT NOT NULL,  -- Made up by the form, so that sending it twice saves one expense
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
-- Version 0.2 had a kind for electric charges. Nothing could show them now.
UPDATE expenses SET kind = 'otro' WHERE kind = 'recarga';
"""
VEHICLES = """
SELECT vehicles.*, max(coalesce(vehicles.km, 0), coalesce(max(expenses.km), 0)) AS last_km, count(expenses.id) AS uses
FROM vehicles LEFT JOIN expenses ON vehicle_id = vehicles.id
WHERE user_id = ? GROUP BY vehicles.id ORDER BY vehicles.id
"""
EXPENSES = """
SELECT expenses.*, vehicles.name AS vehicle, icon, color
FROM expenses JOIN vehicles ON vehicles.id = vehicle_id
WHERE user_id = ? ORDER BY day DESC, expenses.id DESC
"""
ADD_VEHICLE = """
INSERT INTO vehicles (
    user_id, name, icon, color, plate, fuel, km, inspection_due, insurance_due, insurer, policy, parts, notes
) VALUES (
    :user_id, :name, :icon, :color, :plate, :fuel, :km, :inspection_due, :insurance_due, :insurer, :policy,
    :parts, :notes
)
"""
CHANGE_VEHICLE = """
UPDATE vehicles SET
    name = :name, icon = :icon, color = :color, plate = :plate, fuel = :fuel, km = :km,
    inspection_due = :inspection_due, insurance_due = :insurance_due, insurer = :insurer, policy = :policy,
    parts = :parts, notes = :notes
WHERE id = :id AND user_id = :user_id
"""
ADD_EXPENSE = """
INSERT INTO expenses (
    vehicle_id, form_id, kind, day, cents, km, hundredths, price, is_full, work, place, note
) SELECT
    id, :form_id, :kind, :day, :cents, :km, :hundredths, :price, :is_full, :work, :place, :note
FROM vehicles WHERE id = :vehicle_id AND user_id = :user_id
ON CONFLICT DO NOTHING
"""
CHANGE_EXPENSE = """
UPDATE expenses SET
    kind = :kind, day = :day, cents = :cents, km = :km, hundredths = :hundredths, price = :price,
    is_full = :is_full, work = :work, place = :place, note = :note
WHERE id = :id AND vehicle_id IN (SELECT id FROM vehicles WHERE user_id = :user_id)
"""
SET_DUE = {
    "seguro": "UPDATE vehicles SET insurance_due = :day "
    "WHERE id = :id AND user_id = :user_id AND coalesce(insurance_due, '') < :day",
    "itv": "UPDATE vehicles SET inspection_due = :day "
    "WHERE id = :id AND user_id = :user_id AND coalesce(inspection_due, '') < :day",
}


class Garage:
    """Vehicles and expenses of all the users."""

    def __init__(self, store: Store):
        """Add the tables to the database if they are missing."""
        self.connect = store.connect
        with self.connect() as db:
            db.executescript(SCHEMA)

    def vehicles(self, user_id: int) -> list[dict]:
        """Return the vehicles of a user, with the highest kilometers known."""
        with self.connect() as db:
            rows = db.execute(VEHICLES, (user_id,)).fetchall()
        return [{**row, "parts": json.loads(row["parts"])} for row in rows]

    def save_vehicle(self, user_id: int, values: dict, vehicle_id: int | None = None) -> int:
        """Create a vehicle, or change one of the user. Return its id."""
        row = {**values, "parts": json.dumps(values["parts"]), "user_id": user_id, "id": vehicle_id}
        with self.connect() as db:
            if vehicle_id is None:
                return db.execute(ADD_VEHICLE, row).lastrowid
            db.execute(CHANGE_VEHICLE, row)
        return vehicle_id

    def delete_vehicle(self, user_id: int, vehicle_id: int) -> None:
        """Delete a vehicle of the user and its expenses."""
        with self.connect() as db:
            db.execute("DELETE FROM vehicles WHERE id = ? AND user_id = ?", (vehicle_id, user_id))

    def expenses(self, user_id: int) -> list[sqlite3.Row]:
        """Return the expenses of a user, the latest first."""
        with self.connect() as db:
            return db.execute(EXPENSES, (user_id,)).fetchall()

    def add_expense(self, user_id: int, vehicle_id: int, form_id: str, values: dict) -> None:
        """Save an expense of a vehicle of the user, unless the same form has already been saved."""
        with self.connect() as db:
            db.execute(ADD_EXPENSE, {**values, "form_id": form_id, "vehicle_id": vehicle_id, "user_id": user_id})

    def change_expense(self, user_id: int, expense_id: int, values: dict) -> None:
        """Change an expense of the user."""
        with self.connect() as db:
            db.execute(CHANGE_EXPENSE, {**values, "id": expense_id, "user_id": user_id})

    def delete_expense(self, user_id: int, expense_id: int) -> None:
        """Delete an expense of the user."""
        with self.connect() as db:
            db.execute(
                "DELETE FROM expenses WHERE id = ? AND vehicle_id IN (SELECT id FROM vehicles WHERE user_id = ?)",
                (expense_id, user_id),
            )

    def set_due(self, user_id: int, vehicle_id: int, kind: str, day: str) -> None:
        """Save when the insurance or the inspection of a vehicle ends, unless a later day is known."""
        with self.connect() as db:
            db.execute(SET_DUE[kind], {"day": day, "id": vehicle_id, "user_id": user_id})
