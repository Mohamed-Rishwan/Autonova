from flask import Flask, request, jsonify, abort, g
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import CSRFProtect
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from werkzeug.security import generate_password_hash
import os

app = Flask(__name__)

# Use a configurable database URI; default to a file‑based SQLite DB.
app.config.setdefault('SQLALCHEMY_DATABASE_URI',
                      os.getenv('DATABASE_URL', 'sqlite:///app.db'))

# Enforce that a secret key must be provided via environment variable.
# This prevents the use of a hard‑coded fallback secret.
if not os.getenv('SECRET_KEY'):
    raise RuntimeError('SECRET_KEY must be set')
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY')

app.config.setdefault('SESSION_TOKEN_MAX_AGE', 3600)  # seconds

# Initialize extensions
db = SQLAlchemy(app)
csrf = CSRFProtect(app)

# Helper for token verification
def verify_auth_token(token):
    """
    Verifies a signed token and returns the payload (e.g., {'user_id': ..., 'role': ...}).
    Raises abort(401) if verification fails.
    """
    serializer = URLSafeTimedSerializer(app.config['SECRET_KEY'])
    try:
        data = serializer.loads(token,
                                max_age=app.config['SESSION_TOKEN_MAX_AGE'])
        return data
    except (BadSignature, SignatureExpired):
        abort(401, description="Invalid or expired authentication token")

def require_auth(f):
    """
    Decorator that extracts the Bearer token from the Authorization header,
    verifies it, and stores the payload in ``g.current_user``.
    """
    from functools import wraps

    @wraps(f)
    def decorated(*args, **kwargs):
        auth_header = request.headers.get('Authorization', '')
        if not auth_header.startswith('Bearer '):
            abort(401, description="Missing Bearer token")
        token = auth_header.split(' ', 1)[1]
        payload = verify_auth_token(token)
        g.current_user = payload
        return f(*args, **kwargs)
    return decorated

@app.route('/api/v1/users', methods=['PUT'])
@require_auth
def update_user():
    """
    INTENT: 
    Updates a user with the provided data.
    Expected Input: {"id": 1, "email": "test@x.com", "password": "pass", "role": "ADMIN"}
    """
    # CSRF protection for state‑changing request
    csrf.protect()

    data = request.get_json()
    required_fields = ["id", "email", "password", "role"]
    if not data or not all(field in data for field in required_fields):
        abort(400)

    # Basic field validation
    if not data["id"] or not data["email"] or not data["password"] or not data["role"]:
        abort(400)

    if len(data["password"]) < 8 or not any(char.isdigit() for char in data["password"]):
        abort(400)

    # Authorization check: only ADMINs can modify any user;
    # non‑admin users may only modify their own record.
    current_user = g.get('current_user', {})
    if current_user.get('role') != 'ADMIN' and current_user.get('user_id') != data["id"]:
        abort(403, description="Insufficient permissions")

    user = User.query.get(data["id"])
    if not user:
        abort(404, description="User not found")

    user.email = data["email"]
    user.password = generate_password_hash(data["password"])
    user.role = data["role"]
    db.session.commit()

    return jsonify({"message": "User updated successfully"})


if __name__ == "__main__":
    app.run(port=5000)