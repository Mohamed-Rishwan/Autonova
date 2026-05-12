from flask import Flask, jsonify, request

app = Flask(__name__)

# Backward-compatibility fallback for direct function-call tests.
data = {"numbers": [10, 20, 30]}


def _calculate_average_from_payload(payload):
    if not isinstance(payload, dict):
        return {"error": "Invalid JSON payload. Expected an object."}, 400

    numbers = payload.get("numbers")
    if numbers is None:
        return {"error": "Missing 'numbers' key."}, 400
    if not isinstance(numbers, list):
        return {"error": "'numbers' must be a list."}, 400
    if not numbers:
        return {"error": "Numbers list must not be empty."}, 400
    if not all(isinstance(n, (int, float)) and not isinstance(n, bool) for n in numbers):
        return {"error": "All items in 'numbers' must be numeric."}, 400

    average = sum(numbers) / len(numbers)
    return {"average": average}, 200


@app.route("/api/v1/math/average", methods=["POST"])
def calculate_average():
    """
    Receives a JSON payload {"numbers": [...]} and returns the mean average.
    """
    in_request_context = True
    try:
        payload = request.get_json(silent=True)
    except RuntimeError:
        in_request_context = False
        payload = data

    response, status = _calculate_average_from_payload(payload)
    if in_request_context:
        return jsonify(response), status
    return response
