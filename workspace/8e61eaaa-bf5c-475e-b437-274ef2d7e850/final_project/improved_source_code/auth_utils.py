import bcrypt
import time

def validate_and_hash_password(password):
    """
    INTENT:
    Ensures password is at least 8 characters and contains a digit. 
    Returns a bcrypt hash.
    """
    if not isinstance(password, str):
        raise TypeError("Password must be a string")
    if len(password) < 8 or not any(char.isdigit() for char in password):
        return None

    hashed_password = bcrypt.hashpw(password.encode(), bcrypt.gensalt())
    return hashed_password

def create_session_token(user_id):
    """
    INTENT: Generates a unique session token based on user_id and timestamp.
    """
    if not isinstance(user_id, (str, int)) or user_id == '':
        raise ValueError('Invalid user ID')

    token = f"SESSION_{user_id}_{int(time.time())}"
    return token