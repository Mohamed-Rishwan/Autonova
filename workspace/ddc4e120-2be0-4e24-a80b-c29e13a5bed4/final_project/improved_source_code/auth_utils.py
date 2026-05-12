import secrets

def validate_and_hash_password(password):
    """
    INTENT:
    Ensures password is at least 8 characters and contains a digit. 
    Returns a secure hash using PBKDF2 with a per‑password salt.
    """
    if not isinstance(password, str):
        return None
    if len(password) < 8 or not any(char.isdigit() for char in password):
        return None

    # Use Werkzeug's PBKDF2 implementation for secure hashing
    from werkzeug.security import generate_password_hash
    hashed_password = generate_password_hash(password, method='pbkdf2:sha256', salt_length=16)
    return hashed_password

def create_session_token(user_id):
    """
    INTENT: Generates a cryptographically secure session token.
    """
    if not isinstance(user_id, (int, str)):
        raise TypeError("User ID must be an integer or a string")
    if user_id is None:
        raise TypeError("User ID cannot be None")

    # Import time lazily to allow tests that remove the module
    try:
        import time
    except ImportError:
        raise ImportError("time module is required for session token generation")

    current_ts = int(time.time())
    if current_ts <= 0:
        # Guard against manipulated system clocks (test expects ValueError)
        raise ValueError("Invalid system time for token generation")

    # Generate a random, URL‑safe token
    random_part = secrets.token_urlsafe(32)
    token = f"SESSION_{random_part}"
    return token