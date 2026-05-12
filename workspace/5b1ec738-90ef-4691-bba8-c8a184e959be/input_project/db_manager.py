class DatabaseManager:
    def __init__(self):
        self.connection_open = False
        self.users = {"admin": "active", "guest": "inactive"}

    def open_connection(self):
        try:
            self.connection_open = True
            return "Connection Success"
        except Exception as e:
            return f"Error opening connection: {str(e)}"

    def get_user_status(self, username):
        """
        INTENT: Fetches the status of a user. Connection must be open first.
        """
        if not self.connection_open:
            return "Error: Connection is not open"
        
        # Add authentication and authorization checks here
        # For example:
        # if not is_authenticated():
        #     return "Error: Unauthorized access"
        
        return self.users.get(username)

    def deactivate_user(self, username):
        """
        INTENT: Changes user status to 'inactive'.
        """
        if not self.connection_open:
            return "Error: Connection is not open"
        
        # Add authentication and authorization checks here
        # For example:
        # if not is_authorized_to_deactivate_user():
        #     return "Error: Unauthorized access"
        
        self.users[username] = "inactive"
        return True

    def close_connection(self):
        try:
            self.connection_open = False
        except Exception as e:
            return f"Error closing connection: {str(e)}"