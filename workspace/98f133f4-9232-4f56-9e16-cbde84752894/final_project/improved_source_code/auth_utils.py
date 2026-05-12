import bcrypt
import time
import secrets
import logging

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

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

    try:
        hashed_password = bcrypt.hashpw(password.encode(), bcrypt.gensalt())
        return hashed_password
    except Exception as e:
        # Log the actual error internally for debugging purposes
        logger.error(f"Error hashing password: {str(e)}")
        raise Exception("An error occurred while hashing the password") from e

def create_session_token(user_id):
    """
    INTENT: Generates a unique session token based on user_id and timestamp.
    """

    if not isinstance(user_id, (int, str)):
        raise TypeError("User ID must be an integer or string")

    # Use a cryptographically secure pseudo-random number generator
    token = secrets.token_urlsafe(16)
    return token