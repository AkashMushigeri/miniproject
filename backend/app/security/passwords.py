"""Argon2 password hashing, verification, and password strength validation utilities."""

import re
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()

KNOWN_WEAK_PASSWORDS = {
    "adminpass123!",
    "reviewerpass123!",
    "studentpass123!",
    "password123!",
    "password",
    "12345678",
    "changeme",
    "admin123",
}


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored Argon2 hash."""
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def validate_password_strength(password: str, min_length: int = 8, require_special: bool = False) -> str | None:
    """
    Validate password strength. Returns an error message string if invalid, or None if valid.
    """
    if not password or len(password) < min_length:
        return f"Password must be at least {min_length} characters long."
    if len(password) > 128:
        return "Password must be at most 128 characters long."
    if not re.search(r"[A-Z]", password):
        return "Password must include at least one uppercase letter."
    if not re.search(r"[a-z]", password):
        return "Password must include at least one lowercase letter."
    if not re.search(r"\d", password):
        return "Password must include at least one digit."
    if require_special and not re.search(r"[^A-Za-z0-9]", password):
        return "Password must include at least one special character."
    return None
