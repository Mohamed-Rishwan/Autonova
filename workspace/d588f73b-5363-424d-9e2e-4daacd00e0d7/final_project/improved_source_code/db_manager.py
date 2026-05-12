class DatabaseManager:
    def __init__(self):
        self.connection_open = False
        self.users = {"admin": "active", "guest": "inactive"}

    def open_connection(self):
        try:
            self.connection_open = True
            return "Connection Success"
        except Exception as e:
            return {'error': str(e)}

    def get_user_status(self, username):
        """
        INTENT: Fetches the status of a user. Connection must be open first.
        """

        try:
            return self.users.get(username)
        except Exception as e:
            return {'error': str(e)}

    def deactivate_user(self, username):
        """
        INTENT: Changes user status to 'inactive'.
        """

        try:
            self.users[username] = "inactive"
            return True
        except Exception as e:
            return {'error': str(e)}

    def close_connection(self):
        try:
            self.connection_open = False
        except Exception as e:
            return {'error': str(e)}