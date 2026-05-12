import logging

# Configure a basic logger for database operations
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class PermissionError(Exception):
    """Custom exception for unauthorized actions."""
    pass

class DatabaseManager:
    def __init__(self):
        self.connection_open = False
        self.users = {"admin": "active", "guest": "inactive"}

    def open_connection(self):
        self.connection_open = True
        return "Connection Success"

    def get_user_status(self, username):
        """
        INTENT: Fetches the status of a user. Connection must be open first.
        """
        if not self.connection_open:
            logger.warning("Attempted to fetch user status without an open connection.")
            raise RuntimeError("Database connection is not open.")
        return self.users.get(username)

    def deactivate_user(self, username, requester_role=None):
        """
        INTENT: Changes user status to 'inactive'.
        Requires the caller to have an admin role.
        """
        if requester_role != "admin":
            logger.warning(f"Unauthorized deactivation attempt by role '{requester_role}'.")
            raise PermissionError("Only admin users can deactivate accounts.")

        if username not in self.users:
            logger.info(f"User '{username}' not found; cannot deactivate.")
            raise KeyError(f"User '{username}' does not exist.")

        self.users[username] = "inactive"
        logger.info(f"User '{username}' deactivated by admin.")
        return True

    def close_connection(self):
        self.connection_open = False