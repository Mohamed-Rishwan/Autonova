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
            raise Exception("Connection must be open first")

        return self.users.get(username)

    def deactivate_user(self, username):
        """
        INTENT: Changes user status to 'inactive'.
        """

        if username not in self.users:
            raise Exception("User not found")

        self.users[username] = "inactive"
        return True

    def close_connection(self):

        self.connection_open = False