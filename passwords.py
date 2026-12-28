"""Rules, hashes and temporary passwords.

Run it in the server to create an admin, or to let in a user who has forgotten the password.
"""

import os
import re
import secrets
import sys
import unicodedata
from pathlib import Path

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from store import DAY, TEMPORARY_LASTS, Store

MIN_LENGTH = 15
MAX_LENGTH = 128
NAME = re.compile(r"[a-z0-9._-]{3,30}")
NAME_ADVICE = "El nombre lleva entre 3 y 30 letras sin tilde, números, puntos o guiones, y ningún espacio."
# Those with at least the minimum length of the million most used, from SecLists (MIT license).
COMMON = frozenset(
    (Path(__file__).parent / "common_passwords.txt").read_text().splitlines()
)
# Argon2id with the settings that OWASP recommends. More memory would let a few sign-ins fill a small server.
HASHER = PasswordHasher(time_cost=2, memory_cost=19 * 1024, parallelism=1)


def normalize(password: str) -> str:
    """Make equal the letters that look equal, because each device writes the accents in its own way."""
    return unicodedata.normalize("NFKC", password)


def hash_password(password: str) -> str:
    """Return what is stored of a password."""
    return HASHER.hash(normalize(password))


# Checked when the user does not exist, so that the time of the answer does not tell it.
NOBODY = hash_password(secrets.token_urlsafe())


def is_right(password: str, password_hash: str | None) -> bool:
    """Tell whether the password is the one of the hash."""
    # A longer one cannot be right, and it would only keep the server busy.
    if len(password) > MAX_LENGTH:
        return False
    try:
        return HASHER.verify(password_hash or NOBODY, normalize(password))
    except VerifyMismatchError:
        return False


def problem_with(password: str, name: str) -> str | None:
    """Return why a new password is not good enough, and what to do."""
    plain = normalize(password)
    if len(plain) < MIN_LENGTH:
        return f"La contraseña es corta. Usa {MIN_LENGTH} caracteres o más, por ejemplo cuatro palabras."
    if len(password) > MAX_LENGTH or len(plain) > MAX_LENGTH:
        return (
            f"La contraseña es demasiado larga. Usa {MAX_LENGTH} caracteres como mucho."
        )
    if (
        plain.lower() in COMMON
        or name in plain.lower()
        or len(set(plain)) < MIN_LENGTH // 3
    ):
        return "Esa contraseña es fácil de adivinar. Elige otra que no lleve tu nombre."
    return None


def main() -> None:
    """Show a new temporary password for the user of the command line."""
    name = "".join(sys.argv[1:])
    if not NAME.fullmatch(name):
        sys.exit(f"Escribe un nombre de usuario. {NAME_ADVICE}")
    password = secrets.token_urlsafe(16)
    is_new = Store(os.environ["LLENO_DB"]).set_temporary_password(
        name, hash_password(password)
    )
    print("Administrador nuevo:" if is_new else "Contraseña cambiada:", name)
    print("Contraseña temporal:", password)
    print(f"Caduca en {TEMPORARY_LASTS // DAY} días. La app pide cambiarla al entrar.")


if __name__ == "__main__":
    main()
