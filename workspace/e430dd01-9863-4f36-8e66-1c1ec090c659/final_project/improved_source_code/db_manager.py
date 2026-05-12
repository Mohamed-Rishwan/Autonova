import os

class DatabaseManager:
    def __init__(self):
        self.connection_open = False
        self.username = os.environ['USERNAME']
        self.password = os.environ['PASSWORD']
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

        self.users[username] = "inactive"
        return True

    def close_connection(self):

        self.connection_open = False