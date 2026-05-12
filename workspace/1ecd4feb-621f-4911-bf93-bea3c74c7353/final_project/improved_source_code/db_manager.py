class DatabaseManager:
    """
    Simple in‑memory user manager.
    In production this would interface with a real database and never store
    credentials or user states in plain code.
    """

    def __init__(self, initial_users: dict | None = None):
        """
        :param initial_users: Optional mapping of username -> status.
                              Defaults to an empty dict to avoid hard‑coded accounts.
        """
        self.connection_open = False
        # Avoid hard‑coded credentials; start with an empty store unless provided.
        self.users = initial_users.copy() if initial_users else {}

    def open_connection(self):
        self.connection_open = True
        return "Connection Success"

    def get_user_status(self, username):
        """
        Fetches the status of a user. Connection must be open first.
        """
        if not self.connection_open:
            raise Exception("Connection is not open")
        return self.users.get(username)

    def deactivate_user(self, username):
        """
        Changes user status to 'inactive'.
        """
        if not self.connection_open:
            raise Exception("Connection is not open")
        if username in self.users:
            self.users[username] = "inactive"
            return True
        return False

    def add_user(self, username, status="active"):
        """
        Adds a new user to the in‑memory store.
        """
        if not self.connection_open:
            raise Exception("Connection is not open")
        self.users[username] = status
        return True

    def close_connection(self):
        self.connection_open = False