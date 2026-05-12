from flask import Flask, request, jsonify, abort
from auth_utils import verify_session_token

app = Flask(__name__)

def _validate_numbers_payload(data):
    """
    Internal helper to validate the JSON payload for /average.
    Returns a tuple (is_valid, error_message, numbers_list)
    """
    if not isinstance(data, dict):
        return False, "JSON payload must be an object.", None

    if "numbers" not in data:
        return False, "Missing 'numbers' field.", None

    numbers = data["numbers"]
    if not isinstance(numbers, list):
        return False, "'numbers' must be a list.", None

    if not numbers:
        return False, "'numbers' list cannot be empty.", None

    for idx, n in enumerate(numbers):
        if not isinstance(n, (int, float)):
            return False, f"Element at index {idx} is not a number.", None

    return True, None, numbers


@app.route('/api/v1/math/average', methods=['POST'])
def calculate_average():
    """
    INTENT: 
    Receives a list of numbers in JSON format and returns the mean average.
    Expected Input: {"numbers": [10, 20, 30]}
    """

    # ---- Authentication ----
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        abort(401, description="Missing or malformed Authorization header.")
    token = auth_header.split(" ", 1)[1]
    if not verify_session_token(token):
        abort(401, description="Invalid or expired session token.")

    # ---- Payload validation ----
    if not request.is_json:
        abort(400, description="Request payload must be in JSON format.")
    data = request.get_json()
    valid, error_msg, numbers = _validate_numbers_payload(data)
    if not valid:
        abort(400, description=error_msg)

    # ---- Calculation ----
    total = sum(numbers)
    avg = total / len(numbers)

    return jsonify({"average": avg})


if __name__ == "__main__":
    app.run(port=5000)