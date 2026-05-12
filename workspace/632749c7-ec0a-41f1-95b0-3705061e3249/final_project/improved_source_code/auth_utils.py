import bcrypt
import time
import re

def validate_and_hash_password(password):
    """
    INTENT:
    Ensures password is at least 8 characters, contains a digit, an uppercase letter, and a lowercase letter. 
    Returns a bcrypt hash.
    """
    if not isinstance(password, str):
        raise TypeError("Password must be a string")

    if len(password) < 8:
        return None

    if not re.search("[a-z]", password):
        return None

    if not re.search("[A-Z]", password):
        return None

    if not re.search("[0-9]", password):
        return None

    hashed_password = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
    return hashed_password

def create_session_token(user_id):
    """
    INTENT: Generates a unique session token based on user_id and timestamp.
    """
    if not isinstance(user_id, int):
        raise TypeError("User ID must be an integer")

    try:
        token = f"SESSION_{user_id}_{int(time.time())}"
        return token
    except Exception as e:
        raise ValueError("Failed to generate session token") from e