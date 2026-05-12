import sqlite3

class DatabaseManager:
    # Whitelisted table names to prevent arbitrary table creation/injection
    _ALLOWED_TABLES = {"users", "orders"}

    def __init__(self):
        self.connection_open = False
        self.users = {"admin": "active", "guest": "inactive"}
        self.conn = None

    def open_connection(self):
        self.conn = sqlite3.connect(':memory:')
        self.cursor = self.conn.cursor()
        self.connection_open = True
        return "Connection Success"

    def get_user_status(self, username):
        """
        INTENT: Fetches the status of a user. Connection must be open first.
        """

        if not self.connection_open:
            raise Exception("Connection must be open to get user status")
        return self.users.get(username)

    def deactivate_user(self, username):
        """
        INTENT: Changes user status to 'inactive'.
        """

        if not self.connection_open:
            raise Exception("Connection must be open to deactivate user")
        self.users[username] = "inactive"
        return True

    def close_connection(self):
        if self.conn:
            self.conn.close()
            self.conn = None
            self.connection_open = False

    def insert_data(self, table_name, data):
        """
        Securely insert data into a whitelisted table using parameterized queries.
        """
        if not self.connection_open:
            raise Exception("Connection must be open to insert data")

        # Validate table name against whitelist
        if table_name not in self._ALLOWED_TABLES:
            raise ValueError(f"Invalid table name: {table_name}")

        # Ensure required keys exist
        if 'key' not in data or 'value' not in data:
            raise ValueError("Data must contain 'key' and 'value' fields")

        # Create table if it does not exist (safe because table name is validated)
        self.cursor.execute(
            f"CREATE TABLE IF NOT EXISTS {table_name} (key TEXT, value TEXT)"
        )
        # Use parameterized query for inserting values
        self.cursor.execute(
            f"INSERT INTO {table_name} (key, value) VALUES (?, ?)",
            (data['key'], data['value'])
        )
        self.conn.commit()
        return True