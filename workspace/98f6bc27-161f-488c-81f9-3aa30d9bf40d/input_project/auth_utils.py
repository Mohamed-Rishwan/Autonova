import os
import hashlib
import hmac
import base64
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired

# Initialize a serializer for session tokens.
# Use a secret key from the environment if available; otherwise generate a random one.
_SECRET_KEY = os.getenv("SECRET_KEY")
if not _SECRET_KEY:
    # Generate a 32-byte random secret and encode it for use with itsdangerous.
    _SECRET_KEY = base64.urlsafe_b64encode(os.urandom(32)).decode()
_serializer = URLSafeTimedSerializer(_SECRET_KEY)


def _generate_salt(length: int = 16) -> bytes:
    """Generate a cryptographically secure random salt."""
    return os.urandom(length)


def _hash_password(password: str, salt: bytes, iterations: int = 200_000) -> bytes:
    """
    Derive a password hash using PBKDF2-HMAC-SHA256.

    Args:
        password: The plaintext password.
        salt: A per‑user random salt.
        iterations: Number of PBKDF2 iterations (default 200,000).

    Returns:
        The derived key as raw bytes.
    """
    return hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        iterations,
        dklen=32,
    )


def validate_and_hash_password(password: str) -> str | None:
    """
    Validates password complexity and returns a securely hashed password.

    The returned string encodes the salt and hash in the format:
        <salt_hex>$<hash_hex>

    Returns:
        The combined salt and hash string, or None if validation fails.
    """
    if not isinstance(password, str):
        raise TypeError("Password must be a string")

    # Enforce minimum length and at least one digit.
    if len(password) < 8 or not any(char.isdigit() for char in password):
        return None

    salt = _generate_salt()
    derived_key = _hash_password(password, salt)

    # Store as hex for readability.
    salt_hex = salt.hex()
    hash_hex = derived_key.hex()
    return f"{salt_hex}${hash_hex}"


def check_password_match(password: str, stored_hash: str) -> bool:
    """
    Verifies that the provided password matches the stored hash.

    Uses constant‑time comparison to mitigate timing attacks.

    Args:
        password: The plaintext password to verify.
        stored_hash: The stored value produced by `validate_and_hash_password`.

    Returns:
        True if the password matches; False otherwise.
    """
    if not isinstance(password, str):
        raise TypeError("Password must be a string")
    if not isinstance(stored_hash, str):
        raise TypeError("Stored hash must be a string")

    try:
        salt_hex, hash_hex = stored_hash.split("$")
    except ValueError as exc:
        raise ValueError("Stored hash is in an invalid format") from exc

    salt = bytes.fromhex(salt_hex)
    expected_hash = bytes.fromhex(hash_hex)

    computed_hash = _hash_password(password, salt)

    # Constant‑time comparison
    return hmac.compare_digest(computed_hash, expected_hash)


def create_session_token(user_id: int) -> str:
    """
    Generates a signed, timestamped session token for the given user ID.

    The token is created using itsdangerous' URLSafeTimedSerializer,
    which signs the payload with a secret key and includes a timestamp.

    Args:
        user_id: The identifier of the authenticated user.

    Returns:
        A URL‑safe, signed token string.

    Raises:
        TypeError: If `user_id` is None.
    """
    if user_id is None:
        raise TypeError("User ID cannot be None")

    # The payload can be extended with additional claims if needed.
    payload = {"uid": user_id}
    token = _serializer.dumps(payload)
    return token


def verify_session_token(token: str, max_age: int = 3600) -> dict:
    """
    Validates a session token and returns its payload.

    Args:
        token: The token string to verify.
        max_age: Maximum age of the token in seconds (default 1 hour).

    Returns:
        The deserialized payload dictionary.

    Raises:
        BadSignature: If the token signature is invalid.
        SignatureExpired: If the token has expired.
    """
    return _serializer.loads(token, max_age=max_age)