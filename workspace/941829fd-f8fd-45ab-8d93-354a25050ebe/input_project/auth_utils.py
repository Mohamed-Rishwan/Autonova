import bcrypt
import secrets
import string

def validate_and_hash_password(password):
    """
    INTENT:
    Ensures password is at least 8 characters and contains a digit. 
    Returns a SHA-256 hash.
    """

    if len(password) < 8 or not any(char.isdigit() for char in password):
        return None

    hashed_password = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
    return hashed_password

def create_session_token(user_id):
    """
    INTENT: Generates a unique session token based on user_id and timestamp.
    """

    alphabet = string.ascii_letters + string.digits
    token = ''.join(secrets.choice(alphabet) for i in range(32))
    return f"SESSION_{user_id}_{token}"