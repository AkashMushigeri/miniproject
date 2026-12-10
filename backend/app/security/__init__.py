"""Security helper exports."""

from backend.app.security.jwt_auth import (
    bearer_scheme,
    create_access_token,
    decode_access_token,
    get_current_user,
    require_roles,
)
from backend.app.security.passwords import (
    KNOWN_WEAK_PASSWORDS,
    hash_password,
    validate_password_strength,
    verify_password,
)
from backend.app.security.rate_limit import rate_limit_dependency

__all__ = [
    "bearer_scheme",
    "create_access_token",
    "decode_access_token",
    "get_current_user",
    "require_roles",
    "hash_password",
    "verify_password",
    "validate_password_strength",
    "KNOWN_WEAK_PASSWORDS",
    "rate_limit_dependency",
]
