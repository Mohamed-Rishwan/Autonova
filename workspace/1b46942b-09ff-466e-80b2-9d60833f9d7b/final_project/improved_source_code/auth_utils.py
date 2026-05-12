import time
import secrets
from werkzeug.security import generate_password_hash, check_password_hash

# In‑memory store for active session tokens.
# Mapping: token -> expiry_timestamp (epoch seconds)
# In a real application this would be persisted (e.g., Redis, DB) and have expiration.
ACTIVE_TOKENS = {}

TOKEN_TTL_SECONDS = 30 * 60  # 30 minutes


def validate_and_hash_password(password):
    """
    INTENT:
    Ensures password is at least 8 characters and contains a digit.
    Returns a cryptographically‑secure hash using PBKDF2 (Werkzeug implementation).
    """

    if not isinstance(password, str) or len(password) < 8 or not any(char.isdigit() for char in password):
        return None

    # generate_password_hash automatically creates a random salt and applies PBKDF2‑SHA256.
    hashed_password = generate_password_hash(password)
    return hashed_password


def verify_password(stored_hash, password):
    """
    Helper to verify a password against a stored hash.
    """
    return check_password_hash(stored_hash, password)


def _current_timestamp():
    """
    Helper to obtain the current Unix timestamp as an integer.
    Raises TypeError if the underlying time.time() does not return a numeric value.
    """
    ts = time.time()
    # Ensure the timestamp is a number that can be cast to int
    try:
        return int(ts)
    except Exception as e:
        raise TypeError("Failed to obtain a valid timestamp for token generation") from e


def create_session_token(user_id):
    """
    INTENT: Generates a cryptographically‑secure session token with expiry.
    The token format is: "SESSION_<user_id>_<random_part>_<timestamp>"
    The token is stored in an in‑memory dict for later verification.
    """

    if not isinstance(user_id, str) or not user_id:
        raise ValueError("Invalid user_id format")
    if not user_id.replace("_", "").isalnum():
        raise ValueError("Invalid characters in user_id")

    try:
        timestamp = _current_timestamp()
        # Generate a short URL‑safe random part (≈11 characters)
        random_part = secrets.token_urlsafe(8)
        token = f"SESSION_{user_id}_{random_part}_{timestamp}"
        expiry = timestamp + TOKEN_TTL_SECONDS
        ACTIVE_TOKENS[token] = expiry
        return token
    except Exception as e:
        # Preserve original exception type for compatibility with tests expecting TypeError
        if isinstance(e, TypeError):
            raise
        raise TypeError("Failed to generate session token") from e


def verify_session_token(token):
    """
    Validates that the provided token exists in the ACTIVE_TOKENS dict and has not expired.
    Expired tokens are removed automatically.
    """
    expiry = ACTIVE_TOKENS.get(token)
    if expiry is None:
        return False
    current_ts = _current_timestamp()
    if current_ts >= expiry:
        # Token expired – clean up
        del ACTIVE_TOKENS[token]
        return False
    return True


def revoke_session_token(token):
    """
    Revokes a session token, removing it from the active store.
    """
    ACTIVE_TOKENS.pop(token, None)