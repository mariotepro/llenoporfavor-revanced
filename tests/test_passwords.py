"""Tests of the rules of the passwords and of the command that makes them up."""

import runpy
import sys
from pathlib import Path

import pytest

import passwords
from store import Store

FILE = Path(__file__).parents[1] / "passwords.py"


@pytest.mark.parametrize(
    ("password", "problem"),
    [
        ("", "es corta"),
        ("abcdefghijklmn", "es corta"),
        ("abcdefghijklmno", None),
        ("abcdefgh" * 16, None),
        ("abcdefgh" * 16 + "x", "demasiado larga"),
        ("\ufdfa" * 100, "demasiado larga"),
        ("ABCDEFG123456789", "fácil de adivinar"),
        ("aaaaaaaaaaaaaaaaaaaa", "fácil de adivinar"),
        ("me llamo Ana y vivo aquí", "fácil de adivinar"),
        ("cuatro nubes de verano ☁️", None),
    ],
)
def test_rules(password, problem, monkeypatch):
    monkeypatch.setattr(passwords, "COMMON", {"abcdefg123456789"})
    found = passwords.problem_with(password, "ana")
    assert (problem in found) if problem else found is None


def test_the_list_of_common_passwords_can_be_compared():
    assert len(passwords.COMMON) > 10_000
    assert all(
        word == word.lower() and len(word) >= passwords.MIN_LENGTH
        for word in passwords.COMMON
    )


def test_the_accents_of_every_device_are_the_same():
    password_hash = passwords.hash_password("ma\u00f1ana ser\u00e1 otro d\u00eda")
    assert passwords.is_right("man\u0303ana sera\u0301 otro di\u0301a", password_hash)
    assert password_hash.startswith("$argon2id$v=19$m=19456,t=2,p=1$")


def run(monkeypatch, path, *arguments):
    monkeypatch.setenv("LLENO_DB", str(path))
    monkeypatch.setattr(sys, "argv", [str(FILE), *arguments])
    runpy.run_path(str(FILE), run_name="__main__")


def test_the_command_creates_an_admin_and_changes_the_password(
    monkeypatch, tmp_path, capsys
):
    path = tmp_path / "lleno.db"
    for title in ("Administrador nuevo: ana", "Contraseña cambiada: ana"):
        run(monkeypatch, path, "ana")
        first, second, _ = capsys.readouterr().out.splitlines()
        user = Store(str(path)).user("ana")
        assert first == title
        assert passwords.is_right(
            second.removeprefix("Contraseña temporal: "), user["password_hash"]
        )
        assert user["is_admin"]


@pytest.mark.parametrize("arguments", [(), ("Ana",), ("a b",)])
def test_the_command_needs_a_name(monkeypatch, tmp_path, arguments):
    with pytest.raises(SystemExit, match="Escribe un nombre de usuario"):
        run(monkeypatch, tmp_path / "lleno.db", *arguments)
