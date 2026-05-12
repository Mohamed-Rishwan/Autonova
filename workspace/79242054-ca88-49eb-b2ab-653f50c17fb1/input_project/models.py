from app_routes import db

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(120), nullable=False)
    role = db.Column(db.String(120), nullable=False)

    def __repr__(self):
        # Do not expose password hashes in logs or debugging output.
        return f"User('{self.email}', '<hidden>', '{self.role}')"