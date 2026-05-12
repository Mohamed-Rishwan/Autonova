import sqlite3

class DatabaseManager:
    def __init__(self):
        self.connection_open = False
        self.users = {"admin": "active", "guest": "inactive"}
        self.conn = None

    def open_connection(self):
        self.conn = sqlite3.connect(':memory:')
        self.connection_open = True
        return "Connection Success"

    def get_user_status(self, username):
        """
        INTENT: Fetches the status of a user. Connection must be open first.
        """

        cursor = self.conn.cursor()
        cursor.execute("SELECT status FROM users WHERE username = ?", (username,))
        result = cursor.fetchone()
        return result[0] if result else None

    def deactivate_user(self, username):
        """
        INTENT: Changes user status to 'inactive'.
        """

        cursor = self.conn.cursor()
        cursor.execute("UPDATE users SET status = 'inactive' WHERE username = ?", (username,))
        self.conn.commit()
        return True

    def close_connection(self):
        if self.conn:
            self.conn.close()
            self.connection_open = False