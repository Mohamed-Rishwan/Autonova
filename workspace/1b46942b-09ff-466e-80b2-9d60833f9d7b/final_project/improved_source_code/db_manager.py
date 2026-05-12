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

        return self.users.get(username)

    def deactivate_user(self, username):
        """
        INTENT: Changes user status to 'inactive'.
        """

        if not isinstance(username, str) or not username.strip():
            raise ValueError("Invalid username format")
        if username not in self.users:
            raise ValueError("Username does not exist")
        self.users[username] = "inactive"
        return True

    def close_connection(self):

        self.connection_open = False