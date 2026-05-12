class DatabaseManager:
    def __init__(self):
        self.connection_open = False
        self.users = {"admin": "active", "guest": "inactive"}

    def open_connection(self):
        try:
            self.connection_open = True
            return "Connection Success"
        except Exception as e:
            # Log the actual error internally for debugging purposes
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Error opening connection: {str(e)}")
            return "Error opening connection"

    def get_user_status(self, username):
        """
        INTENT: Fetches the status of a user. Connection must be open first.
        """

        if not self.connection_open:
            return "Error: Connection is not open"

        if not isinstance(username, str):
            raise TypeError("Username must be a string")

        return self.users.get(username)

    def deactivate_user(self, username):
        """
        INTENT: Changes user status to 'inactive'.
        """

        if not self.connection_open:
            return "Error: Connection is not open"

        if not isinstance(username, str):
            raise TypeError("Username must be a string")

        self.users[username] = "inactive"
        return True

    def close_connection(self):
        try:
            self.connection_open = False
        except Exception as e:
            # Log the actual error internally for debugging purposes
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Error closing connection: {str(e)}")
            return "Error closing connection"