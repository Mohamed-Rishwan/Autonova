import os
import hashlib
import secrets
import base64
import time
from typing import Dict

# In‑memory store for issued session tokens.
# Mapping: token -> {"user_id": str, "expires_at": float}
# In a real application this would be persisted in a database or cache.
_issued_tokens: Dict[str, Dict[str, object]] = {}

# Default session lifetime (seconds). Adjust as needed.
_SESSION_DURATION = 60 * 60  # 1 hour


def validate_and_hash_password(password: str) -> str | None:
    """
    Validates password complexity and returns a salted PBKDF2‑HMAC‑SHA256 hash.
    The returned string contains the base64‑encoded salt and the hex digest,
    separated by a ``$`` character, e.g. ``<salt>$<hash>``.
    """
    # Enforce minimum length and at least one digit
    if len(password) < 8 or not any(char.isdigit() for char in password):
        return None

    # Generate a 16‑byte cryptographic salt
    salt = os.urandom(16)
    # Derive a hash using PBKDF2 with a high iteration count
    dk = hashlib.pbkdf2_hmac(
        hash_name="sha256",
        password=password.encode(),
        salt=salt,
        iterations=200_000,  # sufficiently high for modern hardware
    )
    # Encode salt for storage and concatenate with the hash
    salt_b64 = base64.urlsafe_b64encode(salt).decode("utf-8")
    hash_hex = dk.hex()
    return f"{salt_b64}${hash_hex}"


def create_session_token(user_id: str) -> str:
    """
    Generates a cryptographically secure random session token, associates it
    with the given ``user_id`` and an expiration timestamp, and stores it in
    the in‑memory token store.
    """
    # Generate a URL‑safe token with enough entropy (256 bits)
    token = secrets.token_urlsafe(32)
    expires_at = time.time() + _SESSION_DURATION
    _issued_tokens[token] = {"user_id": user_id, "expires_at": expires_at}
    return token


def is_token_valid(token: str) -> bool:
    """
    Checks whether a token was previously issued by ``create_session_token`` and
    whether it has not expired.
    """
    token_data = _issued_tokens.get(token)
    if not token_data:
        return False

    # Verify expiration
    if time.time() >= token_data["expires_at"]:
        # Token expired – remove it from the store
        _issued_tokens.pop(token, None)
        return False

    return True


def revoke_token(token: str) -> bool:
    """
    Revokes a previously issued token (e.g., on logout). Returns ``True`` if the
    token existed and was removed, ``False`` otherwise.
    """
    return _issued_tokens.pop(token, None) is not None