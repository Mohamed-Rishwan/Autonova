import os

class DatabaseManager:
    def __init__(self):
        self.connection_open = False
        self.username = os.environ.get('USERNAME', 'default_username')
        self.password = os.environ.get('PASSWORD', 'default_password')
        self.users = {"admin": "active", "guest": "inactive"}

    def open_connection(self):
        self.connection_open = True
        return "Connection Success"

    def get_user_status(self, username):
        """
        INTENT: Fetches the status of a user. Connection must be open first.
        """
        if not self.connection_open:
            raise Exception("Connection is not open")

        return self.users.get(username)

    def deactivate_user(self, username):
        """
        INTENT: Changes user status to 'inactive'.
        """
        if not self.connection_open:
            raise Exception("Connection is not open")

        if not isinstance(username, str):
            raise TypeError("Username must be a string")

        if username not in self.users:
            raise ValueError("User does not exist")

        self.users[username] = "inactive"
        return True

    def close_connection(self):
        self.connection_open = False