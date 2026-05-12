import secrets
from werkzeug.security import generate_password_hash, check_password_hash

def validate_and_hash_password(password):
    """
    INTENT:
    Ensures password is at least 8 characters and contains a digit. 
    Returns a secure password hash using PBKDF2-HMAC-SHA256 with a unique salt.
    """

    if len(password) < 8 or not any(char.isdigit() for char in password):
        return None

    # Generate a salted hash; each call produces a unique hash due to random salt
    hashed_password = generate_password_hash(
        password,
        method='pbkdf2:sha256',
        salt_length=16
    )
    return hashed_password

def verify_password(stored_hash, password):
    """
    Verify a password against the stored hash.
    Returns True if the password matches, False otherwise.
    """
    return check_password_hash(stored_hash, password)

def create_session_token(user_id):
    """
    INTENT: Generates a unique session token based on user_id and timestamp.
    """

    # Use a cryptographically secure random token
    token = secrets.token_urlsafe(32)
    # Optionally, you could associate the token with the user_id and an expiration
    # in a server‑side store, but token generation alone is now secure.
    return token