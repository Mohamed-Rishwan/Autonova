from flask import Flask, request, jsonify, abort
import secrets

app = Flask(__name__)

def divide(a, b):
    """
    INTENT: 
    Receives two numbers and returns their division.
    """
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        raise TypeError("Both inputs must be numbers")
    if b == 0:
        raise ValueError("Cannot divide by zero")
    return a / b

def _require_auth():
    """
    Simple authentication guard for protected endpoints.
    Expects an `Authorization: Bearer <token>` header.
    """
    auth_header = request.headers.get('Authorization', '')
    if not auth_header.startswith('Bearer '):
        abort(401, description="Missing or malformed Authorization header")
    token = auth_header.split(' ', 1)[1]
    # Use the verification helper from auth_utils
    from auth_utils import verify_session_token
    user_id = verify_session_token(token)
    if user_id is None:
        abort(401, description="Invalid session token")
    # In a real app you would also check user permissions here.
    return user_id

@app.route('/api/v1/math/average', methods=['POST'])
def calculate_average():
    """
    INTENT: 
    Receives a list of numbers in JSON format and returns the mean average.
    Expected Input: {"numbers": [10, 20, 30]}
    """
    # Enforce authentication
    _require_auth()

    data = request.get_json()
    if not isinstance(data, dict) or "numbers" not in data:
        raise ValueError("Invalid input format")

    numbers = data.get("numbers")
    if not isinstance(numbers, list) or not all(isinstance(n, (int, float)) for n in numbers):
        raise ValueError("Invalid input format")

    # Guard against excessively large payloads
    MAX_ITEMS = 10_000
    if len(numbers) > MAX_ITEMS:
        raise ValueError(f"Input list exceeds maximum allowed length of {MAX_ITEMS}")

    if len(numbers) == 0:
        raise ValueError("List must contain at least one number")

    total = sum(numbers)
    avg = total / len(numbers)
    return jsonify({"average": avg})

if __name__ == "__main__":
    # For production use a proper WSGI server; this is for local testing only.
    app.run(port=5000)