import bcrypt
import secrets
import logging
import base64

# Configure logger for this module
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class WeakPasswordError(ValueError):
    """Exception raised when a password does not meet security requirements."""
    pass

def validate_and_hash_password(password):
    """
    INTENT:
    Ensures password is at least 8 characters and contains a digit.
    Returns a bcrypt hash (including salt and cost) for valid passwords.
    Raises:
        TypeError: If password is not a string.
        WeakPasswordError: If password fails validation criteria.
    """
    if not isinstance(password, str):
        raise TypeError("Password must be a string.")

    # Validation: minimum length and at least one digit
    if len(password) < 8 or not any(char.isdigit() for char in password):
        raise WeakPasswordError("Password does not meet complexity requirements.")

    try:
        # bcrypt automatically generates a salt and embeds it in the hash
        hashed = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
        # Store as a UTF‑8 string for easy persistence
        return hashed.decode('utf-8')
    except Exception as e:
        logger.exception("Error hashing password.")
        # Propagate the exception to the caller; they can handle it as needed
        raise

def create_session_token(user_id):
    """
    INTENT: Generates a cryptographically secure session token.
    The token format is: "SESSION_<base64_user_id>_<random_urlsafe_string>"
    Raises:
        TypeError: If user_id is not an int.
    """
    if not isinstance(user_id, int):
        raise TypeError("user_id must be an int.")

    try:
        # Encode the integer user_id in a URL‑safe base64 representation to avoid delimiter issues
        user_id_bytes = str(user_id).encode('utf-8')
        encoded_user_id = base64.urlsafe_b64encode(user_id_bytes).decode('utf-8').rstrip('=')

        random_part = secrets.token_urlsafe(32)
        token = f"SESSION_{encoded_user_id}_{random_part}"
        return token
    except Exception as e:
        logger.exception("Failed to generate session token.")
        raise