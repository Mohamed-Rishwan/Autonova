import sqlite3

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

        self.users[username] = "inactive"
        return True

    def close_connection(self):

        self.connection_open = False

    def add_user(self, email, role):
        """
        INTENT: Adds a user to the database.
        """
        self.users[email] = role

    def update_user_role(self, email, role):
        """
        INTENT: Updates the role of a user.
        """
        if email in self.users:
            self.users[email] = role
        else:
            raise ValueError("User not found")

    def drop_table(self):
        """
        INTENT: Drops the users table.
        """
        # TO DO: Implement this function
        pass