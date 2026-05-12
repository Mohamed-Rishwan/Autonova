class DatabaseManager:
    def __init__(self):
        self.connection_open = False
        # self.users = {"admin": "active", "guest": "inactive"}  # Removed hardcoded user data
        self.users = {}  # Initialize an empty dictionary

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
        if not isinstance(username, str) or username == '':
            raise ValueError("Username cannot be empty")
        if username not in self.users:
            self.users[username] = "inactive"

        self.users[username] = "inactive"
        return True

    def close_connection(self):
        self.connection_open = False