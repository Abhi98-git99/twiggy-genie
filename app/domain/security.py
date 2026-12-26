"""Tokens and passwords. Tokens are random, shown once, and only their hash is stored."""

import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError

hasher = PasswordHasher()


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def hash_password(password: str) -> str:
    return hasher.hash(password)


def verify_password(stored_hash: str, password: str) -> bool:
    try:
        return hasher.verify(stored_hash, password)
    except VerificationError:
        return False
