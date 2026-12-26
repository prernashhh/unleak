"""Argon2id password policy and hashing. No routes and no storage."""

import unicodedata
from functools import lru_cache
from pathlib import Path
from threading import BoundedSemaphore

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from pydantic import SecretStr

MIN_LENGTH = 15
MAX_LENGTH = 256
_HASHER = PasswordHasher(
    time_cost=3, memory_cost=65536, parallelism=4, hash_len=32, salt_len=16, type=Type.ID,
)
# Each hash holds 64 MiB, so concurrency is bounded per process.
_SLOTS = BoundedSemaphore(2)
_BLOCKLIST = Path(__file__).parent / "data" / "breached_passwords.txt"


class HasherBusy(Exception):
    """All hashing slots are in use. Callers answer 429."""


def _normalize(password: SecretStr) -> str:
    return unicodedata.normalize("NFC", password.get_secret_value())


@lru_cache
def _blocked() -> frozenset[str]:
    lines = _BLOCKLIST.read_text(encoding="utf-8").splitlines()
    entries = frozenset(line.casefold() for line in lines if line and not line.startswith("#"))
    if not entries:
        raise RuntimeError("Password blocklist unavailable")
    return entries


def password_problem(password: SecretStr) -> str | None:
    """Return a fixed reason code for an unacceptable new password."""
    value = _normalize(password)
    if len(value) < MIN_LENGTH or not value.strip():
        return "too_short"
    if len(value) > MAX_LENGTH:
        return "too_long"
    folded = value.casefold()
    # A unit of up to four characters repeated, such as "abababababababab".
    repeated = any(folded == (folded[:n] * len(folded))[:len(folded)] for n in range(1, 5))
    if repeated or folded in _blocked():
        return "too_common"
    return None


def _bounded(work):
    if not _SLOTS.acquire(blocking=False):
        raise HasherBusy
    try:
        return work()
    finally:
        _SLOTS.release()


def hash_password(password: SecretStr) -> str:
    if password_problem(password):
        raise ValueError("Unacceptable password")
    return _bounded(lambda: _HASHER.hash(_normalize(password)))


def verify_password(encoded: str, password: SecretStr) -> bool:
    if len(password.get_secret_value()) > MAX_LENGTH:
        return False

    def check():
        try:
            return _HASHER.verify(encoded, _normalize(password))
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False

    return _bounded(check)


def needs_rehash(encoded: str) -> bool:
    return _HASHER.check_needs_rehash(encoded)
