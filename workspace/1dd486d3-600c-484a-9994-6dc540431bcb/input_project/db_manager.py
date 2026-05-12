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
            return jsonify({"error": "Connection not open"}), 401
        return self.users.get(username)

    def deactivate_user(self, username):
        """
        INTENT: Changes user status to 'inactive'.
        """
        if not self.connection_open:
            return jsonify({"error": "Connection not open"}), 401
        if not self.is_admin(username):
            return jsonify({"error": "Unauthorized"}), 401
        self.users[username] = "inactive"
        return True

    def close_connection(self):

        self.connection_open = False

    def is_admin(self, username):
        # Add your logic to check if the user is admin
        # For example:
        return username == "admin"