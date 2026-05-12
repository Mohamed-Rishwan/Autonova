from flask import Flask, request, jsonify, abort
from flask_sqlalchemy import SQLAlchemy
import time
from auth_utils import is_token_valid

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
db = SQLAlchemy(app)

# Simple in‑memory rate‑limit tracker: {ip: [timestamp1, timestamp2, ...]}
_RATE_LIMIT_WINDOW = 60  # seconds
_RATE_LIMIT_MAX_CALLS = 30
_rate_limit_store = {}


def _rate_limited(ip: str) -> bool:
    """Return True if the IP has exceeded the allowed request rate."""
    now = time.time()
    timestamps = _rate_limit_store.get(ip, [])
    # Keep only timestamps within the window
    timestamps = [ts for ts in timestamps if now - ts < _RATE_LIMIT_WINDOW]
    timestamps.append(now)
    _rate_limit_store[ip] = timestamps
    return len(timestamps) > _RATE_LIMIT_MAX_CALLS


@app.route('/api/v1/math/average', methods=['POST'])
def calculate_average():
    """
    Receives a list of numbers in JSON format and returns the mean average.
    Expected Input: {"numbers": [10, 20, 30]}
    """
    # ---- Authentication ----
    auth_header = request.headers.get('Authorization')
    if not auth_header or not auth_header.startswith('Bearer '):
        abort(401, description="Missing or malformed Authorization header")
    token = auth_header.split(' ', 1)[1]
    if not is_token_valid(token):
        abort(401, description="Invalid session token")

    # ---- Rate limiting ----
    client_ip = request.remote_addr or 'unknown'
    if _rate_limited(client_ip):
        abort(429, description="Too many requests")

    # ---- Input validation ----
    if not request.is_json:
        abort(400, description="Request body must be JSON")
    data = request.get_json()
    if not isinstance(data, dict) or "numbers" not in data:
        abort(400, description="JSON must contain a 'numbers' field")
    numbers = data["numbers"]
    if not isinstance(numbers, list) or not numbers:
        abort(400, description="'numbers' must be a non‑empty list")
    if not all(isinstance(n, (int, float)) for n in numbers):
        abort(400, description="All items in 'numbers' must be numeric")

    # ---- Calculation ----
    total = sum(numbers)
    avg = total / len(numbers)
    return jsonify({"average": avg})


if __name__ == "__main__":
    app.run(port=5000)