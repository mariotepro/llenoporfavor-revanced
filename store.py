"""Data of the app, in a SQLite file."""

import hashlib
import secrets
import sqlite3
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager

HOUR = 60 * 60
DAY = 24 * HOUR
SESSION_UNUSED = 90 * DAY
SESSION_LASTS = 365 * DAY
# Writing to the disk in every visit would be slow.
VISIT_INTERVAL = HOUR
INVITATION_LASTS = 7 * DAY
TEMPORARY_LASTS = 7 * DAY
ACCESS_KEPT = 30 * DAY
LOCK_SECONDS = 5

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    is_admin INTEGER NOT NULL DEFAULT 0,
    temporary_until INTEGER,  -- Only while the password is the one that the server made up
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    created_at INTEGER NOT NULL,
    seen_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS sessions_by_user ON sessions (user_id);
CREATE TABLE IF NOT EXISTS invitations (
    code_hash TEXT PRIMARY KEY,
    expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS accesses (
    id INTEGER PRIMARY KEY,
    happened_at INTEGER NOT NULL,
    event TEXT NOT NULL,
    address TEXT NOT NULL,
    user_id INTEGER REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS accesses_by_user ON accesses (user_id);
"""


class UnknownInvitation(Exception):
    """The invitation does not exist, has been used or is too old."""


class NameTaken(Exception):
    """Another user has that name."""


def digest(secret: str) -> str:
    """Return what is stored of a random secret, so that whoever reads the database cannot use it."""
    return hashlib.sha256(secret.encode()).hexdigest()


class Store:
    """Users, sessions, invitations and accesses."""

    def __init__(self, path: str, clock: Callable[[], float] = time.time):
        """Open the file, or create it."""
        self.path = path
        self.clock = clock
        with self.connect() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Open a connection whose changes are all saved, or none of them if something fails."""
        db = sqlite3.connect(self.path, timeout=LOCK_SECONDS)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def now(self) -> int:
        """Return the current time in seconds."""
        return int(self.clock())

    def user(self, name: str) -> dict | None:
        """Return the user with that name."""
        with self.connect() as db:
            found = db.execute("SELECT * FROM users WHERE name = ?", (name,)).fetchone()
        return dict(found) if found else None

    def set_temporary_password(self, name: str, password_hash: str) -> bool:
        """Create an admin, or change the password of an existing user. Tell whether the user is new."""
        with self.connect() as db:
            changed = db.execute(
                "UPDATE users SET password_hash = ?, temporary_until = ? WHERE name = ?",
                (password_hash, self.now() + TEMPORARY_LASTS, name),
            ).rowcount
            db.execute(
                "DELETE FROM sessions WHERE user_id = (SELECT id FROM users WHERE name = ?)",
                (name,),
            )
            if not changed:
                db.execute(
                    "INSERT INTO users (name, password_hash, is_admin, temporary_until, created_at) "
                    "VALUES (?, ?, 1, ?, ?)",
                    (name, password_hash, self.now() + TEMPORARY_LASTS, self.now()),
                )
        return not changed

    def change_password(self, user_id: int, password_hash: str) -> None:
        """Save the password that the user has chosen and close all their sessions."""
        with self.connect() as db:
            db.execute(
                "UPDATE users SET password_hash = ?, temporary_until = NULL WHERE id = ?",
                (password_hash, user_id),
            )
            db.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))

    def invite(self) -> str:
        """Return a new code to create one account."""
        code = secrets.token_hex(10)
        with self.connect() as db:
            db.execute("DELETE FROM invitations WHERE expires_at <= ?", (self.now(),))
            db.execute(
                "INSERT INTO invitations VALUES (?, ?)",
                (digest(code), self.now() + INVITATION_LASTS),
            )
        return code

    def is_invited(self, code: str) -> bool:
        """Tell whether the code can still create an account."""
        with self.connect() as db:
            found = db.execute(
                "SELECT 1 FROM invitations WHERE code_hash = ? AND expires_at > ?",
                (digest(code), self.now()),
            )
            return found.fetchone() is not None

    def register(self, code: str, name: str, password_hash: str) -> int:
        """Create a user with an invitation, which is spent only if everything goes well."""
        with self.connect() as db:
            spent = db.execute(
                "DELETE FROM invitations WHERE code_hash = ? AND expires_at > ?",
                (digest(code), self.now()),
            )
            if not spent.rowcount:
                raise UnknownInvitation
            try:
                created = db.execute(
                    "INSERT INTO users (name, password_hash, created_at) VALUES (?, ?, ?)",
                    (name, password_hash, self.now()),
                )
            except sqlite3.IntegrityError as error:
                raise NameTaken from error
            return created.lastrowid

    def open_session(self, user_id: int) -> str:
        """Return the secret of a new session, and forget the old ones of everybody."""
        token, now = secrets.token_urlsafe(32), self.now()
        with self.connect() as db:
            db.execute(
                "DELETE FROM sessions WHERE seen_at <= ? OR created_at <= ?",
                (now - SESSION_UNUSED, now - SESSION_LASTS),
            )
            db.execute(
                "INSERT INTO sessions VALUES (?, ?, ?, ?)",
                (digest(token), user_id, now, now),
            )
        return token

    def session_user(self, token: str) -> sqlite3.Row | None:
        """Return whose session it is, if it is still open."""
        now = self.now()
        with self.connect() as db:
            user = db.execute(
                "SELECT users.*, seen_at FROM users JOIN sessions ON user_id = users.id "
                "WHERE token_hash = ? AND seen_at > ? AND sessions.created_at > ?",
                (digest(token), now - SESSION_UNUSED, now - SESSION_LASTS),
            ).fetchone()
            if user and user["seen_at"] <= now - VISIT_INTERVAL:
                db.execute(
                    "UPDATE sessions SET seen_at = ? WHERE token_hash = ?",
                    (now, digest(token)),
                )
        return user

    def close_session(self, token: str) -> None:
        """Make a session useless."""
        with self.connect() as db:
            db.execute("DELETE FROM sessions WHERE token_hash = ?", (digest(token),))

    def record_access(
        self, event: str, address: str, user_id: int | None = None
    ) -> None:
        """Write down who did something with an account, and forget what is too old."""
        with self.connect() as db:
            db.execute(
                "DELETE FROM accesses WHERE happened_at <= ?",
                (self.now() - ACCESS_KEPT,),
            )
            db.execute(
                "INSERT INTO accesses (happened_at, event, address, user_id) VALUES (?, ?, ?, ?)",
                (self.now(), event, address, user_id),
            )
