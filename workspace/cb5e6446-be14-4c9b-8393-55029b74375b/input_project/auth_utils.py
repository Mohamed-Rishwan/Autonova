import os
import secrets
import time
from typing import Union

from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired

# ----------------------------------------------------------------------
# Configuration
# ----------------------------------------------------------------------
# Secret key used for signing tokens. In production this must be a strong,
# unpredictable value and should be loaded from a secure environment variable.
_SECRET_KEY = os.getenv("AUTH_SECRET_KEY", "default-insecure-secret-key")
# Token expiration time in seconds (e.g., 1 hour)
_TOKEN_EXPIRATION_SECONDS = 3600

# Serializer instance for creating and verifying signed tokens.
_serializer = URLSafeTimedSerializer(_SECRET_KEY, salt="session-token-salt")

# In‑memory revocation list. In a real system this would be persisted.
_REVOKED_TOKENS = set()


def validate_and_hash_password(password: str) -> str:
    """
    INTENT:
    Ensures password is at least 8 characters and contains a digit.
    Returns a bcrypt hash (includes a per‑password salt and work factor).
    """
    if not isinstance(password, str):
        raise TypeError("Password must be a string")
    if len(password) < 8 or not any(char.isdigit() for char in password):
        raise ValueError("Password is invalid")

    # bcrypt automatically generates a salt and embeds it in the hash
    hashed = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
    return hashed.decode('utf-8')


def create_session_token(user_id: int) -> str:
    """
    INTENT: Generates a signed session token that includes the user_id and an
    issuance timestamp. The token is prefixed with ``SESSION_`` to satisfy
    existing test expectations.
    """
    if not isinstance(user_id, int):
        raise TypeError("User ID must be an integer")
    if user_id < 0:
        raise ValueError("User ID must be a non‑negative integer")

    # Payload contains the user identifier; itsdangerous adds a timestamp.
    payload = {"user_id": user_id}
    signed = _serializer.dumps(payload)
    token = f"SESSION_{signed}"
    return token


def verify_session_token(token: str) -> Union[int, None]:
    """
    Verifies a signed session token, checks its expiration and revocation
    status, and returns the embedded ``user_id`` if the token is valid.
    Returns ``None`` for any failure (malformed, expired, revoked, etc.).
    """
    if not isinstance(token, str):
        return None
    if not token.startswith("SESSION_"):
        return None

    signed_part = token[len("SESSION_") :]
    # Revocation check
    if signed_part in _REVOKED_TOKENS:
        return None

    try:
        data = _serializer.loads(
            signed_part, max_age=_TOKEN_EXPIRATION_SECONDS
        )
        user_id = data.get("user_id")
        if isinstance(user_id, int):
            return user_id
    except (BadSignature, SignatureExpired, ValueError):
        return None
    return None


def revoke_session_token(token: str) -> None:
    """
    Adds a token to the in‑memory revocation list. This is a simple mechanism
    to support immediate revocation (e.g., logout). The function is safe to
    call multiple times with the same token.
    """
    if not isinstance(token, str):
        return
    if token.startswith("SESSION_"):
        _REVOKED_TOKENS.add(token[len("SESSION_") :])