from flask import Flask, request, jsonify, abort, g
import jwt

app = Flask(__name__)

def divide(a, b):
    """
    INTENT: 
    Receives two numbers and returns their average.
    Expected Input: a, b
    """
    if b == 0:
        raise ZeroDivisionError("Cannot divide by zero")
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        raise TypeError("Both inputs must be numbers")
    total = a + b
    avg = total / 2
    return avg

def _require_authentication():
    """
    Verify JWT token from the Authorization header.
    """
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        abort(401, description="Missing Authorization header")
    parts = auth_header.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        abort(401, description="Invalid Authorization header format")
    token = parts[1]
    try:
        # Decode JWT using the Flask app's secret key
        payload = jwt.decode(token, app.config.get('SECRET_KEY', ''), algorithms=['HS256'])
        # Store user identifier in Flask's global context for downstream use
        g.user_id = payload.get('sub')
        if g.user_id is None:
            abort(401, description="Invalid token payload")
    except jwt.ExpiredSignatureError:
        abort(401, description="Token has expired")
    except jwt.InvalidTokenError:
        abort(401, description="Invalid token")

@app.route('/api/v1/math/average', methods=['POST'])
def calculate_average():
    """
    INTENT: 
    Receives a list of numbers in JSON format and returns the mean average.
    Expected Input: {"numbers": [10, 20, 30]}
    """
    # Authentication placeholder (low‑severity issue mitigation)
    _require_authentication()

    data = request.get_json()
    if not data:
        abort(400, description="Invalid JSON payload")
    numbers = data.get("numbers")
    if numbers is None:
        abort(400, description="Missing 'numbers' key in JSON input")
    if not isinstance(numbers, list):
        abort(400, description="Input 'numbers' must be a list")
    if not numbers:  # ZeroDivisionError mitigation
        return jsonify({"error": "Numbers list must not be empty"}), 400
    if not all(isinstance(n, (int, float)) for n in numbers):
        abort(400, description="All numbers in the list must be numbers")
    total = sum(numbers)
    avg = total / len(numbers)
    return jsonify({"average": avg})

if __name__ == "__main__":
    app.run(port=5000)