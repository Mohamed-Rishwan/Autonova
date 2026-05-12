import hashlib
import secrets
import time
import base64
import os
import hmac

# Constants for password hashing
_SALT_LENGTH = 16  # 128-bit salt
_HASH_ITERATIONS = 100_000
_HASH_NAME = "sha256"
_HASH_LENGTH = 32  # 256-bit derived key


def _constant_time_compare(val1: bytes, val2: bytes) -> bool:
    """Return True if the two byte strings are equal, using a constant‑time comparison."""
    return hmac.compare_digest(val1, val2)


def validate_and_hash_password(password: str) -> str | None:
    """
    Validates password policy and returns a salted PBKDF2‑HMAC hash.
    The returned string format is: ``salt$hash`` where both parts are base64‑encoded.
    Returns ``None`` if the password does not meet the policy.
    """
    if not isinstance(password, str):
        raise TypeError("Password must be a string")

    # Enforce minimum length and at least one digit
    if len(password) < 8 or not any(char.isdigit() for char in password):
        return None

    # Generate a cryptographically secure random salt
    salt = os.urandom(_SALT_LENGTH)

    # Derive the key using PBKDF2‑HMAC
    dk = hashlib.pbkdf2_hmac(
        _HASH_NAME,
        password.encode(),
        salt,
        _HASH_ITERATIONS,
        dklen=_HASH_LENGTH,
    )

    # Encode both components for storage
    b64_salt = base64.urlsafe_b64encode(salt).decode().rstrip("=")
    b64_hash = base64.urlsafe_b64encode(dk).decode().rstrip("=")

    return f"{b64_salt}${b64_hash}"


def verify_password(stored: str, provided_password: str) -> bool:
    """
    Verifies a password against the stored ``salt$hash`` value.
    Uses constant‑time comparison to mitigate timing attacks.
    """
    if not isinstance(stored, str) or not isinstance(provided_password, str):
        raise TypeError("Both stored hash and provided password must be strings")

    try:
        b64_salt, b64_hash = stored.split("$")
        salt = base64.urlsafe_b64decode(b64_salt + "==")
        expected_hash = base64.urlsafe_b64decode(b64_hash + "==")
    except (ValueError, base64.binascii.Error):
        # Malformed stored value
        return False

    dk = hashlib.pbkdf2_hmac(
        _HASH_NAME,
        provided_password.encode(),
        salt,
        _HASH_ITERATIONS,
        dklen=_HASH_LENGTH,
    )
    return _constant_time_compare(dk, expected_hash)


def create_session_token(user_id: int) -> str:
    """
    Generates a cryptographically secure session token.
    The token format is ``SESSION_<user_id>_<random>`` where ``random`` is a URL‑safe
    base64 string with at least 256 bits of entropy.
    """
    if not isinstance(user_id, int):
        raise TypeError("User ID must be an integer")

    # Include a secure random component; keep the original prefix for compatibility
    random_part = secrets.token_urlsafe(32)  # ~256 bits of entropy
    token = f"SESSION_{user_id}_{random_part}"
    return token