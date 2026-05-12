class DatabaseManager:
    def __init__(self):
        self.connection_open = False
        self.users = {}

    def open_connection(self):
        try:
            # Establish a secure database connection
            # For demonstration purposes, we'll use a simple dictionary
            self.users = {"admin": "active", "guest": "inactive"}
            self.connection_open = True
            return "Connection Success"
        except Exception as e:
            return str(e)

    def get_user_status(self, username):
        """
        INTENT: Fetches the status of a user. Connection must be open first.
        """

        if not self.connection_open:
            raise RuntimeError("Database connection must be open")

        if not isinstance(username, str):
            raise TypeError("Username must be a string")

        return self.users.get(username)

    def deactivate_user(self, username):
        """
        INTENT: Changes user status to 'inactive'.
        """

        if not self.connection_open:
            raise RuntimeError("Database connection must be open")

        if not isinstance(username, str):
            raise TypeError("Username must be a string")

        self.users[username] = "inactive"
        return True

    def close_connection(self):
        self.connection_open = False