import time
import secrets
import hmac
import hashlib
import bcrypt
from flask import current_app

# In‑memory session store mapping opaque tokens to user data.
# In a real application this would be a persistent store (e.g., Redis, DB).
_SESSION_STORE = {}


def validate_and_hash_password(password):
    """
    INTENT:
    Ensures password is at least 8 characters, contains a digit, and has no null bytes.
    Returns a bcrypt hash.
    """

    # Type check
    if not isinstance(password, str):
        return None

    # Basic policy checks
    if len(password) < 8 or not any(char.isdigit() for char in password):
        return None

    # Reject passwords containing null bytes or other non‑printable control characters
    if "\x00" in password or any(ord(c) < 32 for c in password):
        return None

    # Generate bcrypt salt and hash
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password.encode('utf-8'), salt)

    # Return the hash as a UTF‑8 string
    return hashed.decode('utf-8')


def create_session_token(user_id):
    """
    INTENT: Generates a cryptographically secure session token without embedding
    the raw user identifier. The token is stored server‑side in an in‑memory
    mapping to the associated user data.
    """

    if not isinstance(user_id, str):
        raise TypeError("User ID must be a string")

    # Generate a random opaque token
    token = secrets.token_urlsafe(32)

    # Store the association server‑side
    _SESSION_STORE[token] = {
        "user_id": user_id,
        "timestamp": int(time.time())
    }

    # Optionally, a short HMAC signature can be added to protect against token tampering,
    # but since the token itself is random and stored server‑side, the signature is not
    # strictly required for confidentiality.
    secret_key = current_app.config.get('SECRET_KEY')
    if not secret_key:
        raise RuntimeError("SECRET_KEY is not configured for the Flask app")

    signature = hmac.new(
        secret_key.encode('utf-8'),
        token.encode('utf-8'),
        hashlib.sha256
    ).hexdigest()

    # Return token with signature (opaque to the client)
    return f"{token}:{signature}"