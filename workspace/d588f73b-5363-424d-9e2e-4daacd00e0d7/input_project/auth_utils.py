import bcrypt
import secrets


def validate_and_hash_password(password):
    """
    Ensure password is at least 8 chars, contains a digit, and return bcrypt hash.
    """
    if not isinstance(password, str):
        return None
    if len(password) < 8 or not any(char.isdigit() for char in password):
        return None
    hashed_password = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())
    return hashed_password.decode("utf-8")


def create_session_token(user_id: str) -> str:
    """
    Generate a cryptographically secure session token.
    """
    if not user_id:
        raise ValueError("user_id is required")
    return secrets.token_urlsafe(32)
