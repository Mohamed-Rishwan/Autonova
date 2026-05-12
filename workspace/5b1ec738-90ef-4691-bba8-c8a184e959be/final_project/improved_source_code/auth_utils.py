import bcrypt
import time
import os

def validate_and_hash_password(password):
    """
    INTENT:
    Ensures password is at least 8 characters and contains a digit. 
    Returns a bcrypt hash.
    """

    if len(password) < 8 or not any(char.isdigit() for char in password):
        return None

    hashed_password = bcrypt.hashpw(password.encode(), bcrypt.gensalt())
    return hashed_password

def create_session_token(user_id):
    """
    INTENT: Generates a unique session token based on user_id and timestamp.
    """
    prefix = os.environ.get('SESSION_TOKEN_PREFIX', 'SESSION')
    token = f"{prefix}_{user_id}_{int(time.time())}"
    return token