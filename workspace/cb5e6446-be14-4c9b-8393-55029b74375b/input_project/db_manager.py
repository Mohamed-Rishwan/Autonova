import os
import bcrypt
from typing import Dict, Any

class DatabaseManager:
    """
    Simple in‑memory user manager.
    Passwords are stored as bcrypt hashes to avoid plain‑text storage.
    The initial user list is empty; users should be added via `add_user`.
    """

    def __init__(self):
        self.connection_open = False
        # Start with an empty user store; tests add users explicitly.
        self.users: Dict[str, Any] = {}

    def open_connection(self):
        self.connection_open = True
        return "Connection Success"

    def get_user_status(self, username):
        """
        INTENT: Fetches the status of a user. Connection must be open first.
        """
        return self.users.get(username)

    def deactivate_user(self, username):
        """
        INTENT: Changes user status to 'inactive'.
        """
        self.users[username] = "inactive"
        return True

    def close_connection(self):
        self.connection_open = False

    def add_user(self, username: str, password: str, role: str):
        """
        INTENT: Adds a new user to the database.
        The password is hashed with bcrypt before storage.
        """
        if not isinstance(username, str) or not isinstance(password, str) or not isinstance(role, str):
            raise TypeError("All inputs must be strings")
        # Generate a bcrypt hash (includes a per‑password salt)
        hashed = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
        # Store the hash as a UTF‑8 string for easy JSON‑ability
        self.users[username] = {"password": hashed.decode('utf-8'), "role": role}

    def update_user_role(self, email: str, role: str):
        """
        INTENT: Updates the role of a user.
        """
        if not isinstance(email, str) or not isinstance(role, str):
            raise TypeError("Both inputs must be strings")
        if email not in self.users:
            raise KeyError("User not found")
        # Preserve existing password hash
        existing = self.users[email]
        if isinstance(existing, dict):
            existing["role"] = role
        else:
            # If the user entry is not a dict (e.g., "inactive"), replace it
            self.users[email] = {"password": "", "role": role}
        return True

    def delete_user(self, username: str):
        """
        INTENT: Deletes a user from the database.
        """
        if not isinstance(username, str):
            raise TypeError("Username must be a string")
        if username not in self.users:
            raise KeyError("User not found")
        del self.users[username]