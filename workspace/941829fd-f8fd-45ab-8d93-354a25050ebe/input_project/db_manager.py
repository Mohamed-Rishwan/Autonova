import os
import sqlite3

class DatabaseManager:
    def __init__(self, db_name='users.db'):
        self.db_name = db_name
        self.connection = None

    def open_connection(self):
        self.connection = sqlite3.connect(self.db_name)
        return "Connection Success"

    def get_user_status(self, username):
        """
        INTENT: Fetches the status of a user. Connection must be open first.
        """

        if not self.connection:
            return None

        cursor = self.connection.cursor()
        cursor.execute("SELECT status FROM users WHERE username=?", (username,))
        user_status = cursor.fetchone()
        if user_status:
            return user_status[0]
        else:
            return None

    def deactivate_user(self, username):
        """
        INTENT: Changes user status to 'inactive'.
        """

        if not self.connection:
            return False

        cursor = self.connection.cursor()
        cursor.execute("UPDATE users SET status='inactive' WHERE username=?", (username,))
        self.connection.commit()
        return True

    def close_connection(self):
        if self.connection:
            self.connection.close()
            self.connection = None