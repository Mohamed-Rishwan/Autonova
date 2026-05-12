import re
import secrets
from werkzeug.security import generate_password_hash

def validate_and_hash_password(password):
    """
    INTENT:
    Ensures password is at least 8 characters and contains a digit. 
    Returns a securely hashed password using PBKDF2‑SHA256.
    """

    if not isinstance(password, str):
        raise TypeError("Password must be a string")

    if len(password) < 8 or not re.search(r"\d", password):
        return None

    # Use Werkzeug's recommended password hashing (PBKDF2 with SHA‑256)
    hashed_password = generate_password_hash(password, method='pbkdf2:sha256', salt_length=16)
    return hashed_password

def create_session_token(user_id):
    """
    INTENT: Generates a cryptographically secure session token.
    The token does not embed predictable data such as timestamps.
    """

    if not isinstance(user_id, int):
        raise ValueError("User ID must be an integer")

    # Generate a URL‑safe token with sufficient entropy (256 bits)
    token = secrets.token_urlsafe(32)
    return token