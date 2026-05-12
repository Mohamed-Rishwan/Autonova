import bcrypt
import secrets

def validate_and_hash_password(password):
    """
    INTENT:
    Ensures password is at least 8 characters and contains a digit. 
    Returns a hashed password using bcrypt.
    """

    if len(password) < 8 or not any(char.isdigit() for char in password):
        return None

    hashed_password = bcrypt.hashpw(password.encode(), bcrypt.gensalt())
    return hashed_password

def create_session_token(user_id):
    """
    INTENT: Generates a unique session token based on user_id and a secure random number.
    """

    token = secrets.token_urlsafe(16)
    return token