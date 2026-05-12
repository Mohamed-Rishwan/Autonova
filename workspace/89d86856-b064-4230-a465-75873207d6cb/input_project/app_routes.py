from flask import Flask, request, jsonify

app = Flask(__name__)

# Enforce a maximum request body size (e.g., 1 MB) to mitigate DoS via large payloads
app.config['MAX_CONTENT_LENGTH'] = 1 * 1024 * 1024  # 1 megabyte

# Define a reasonable upper bound for the number of items processed in the average calculation
MAX_NUMBERS_ALLOWED = 10_000


@app.route('/api/v1/math/average', methods=['POST'])
def calculate_average():
    """
    INTENT: 
    Receives a list of numbers in JSON format and returns the mean average.
    Expected Input: {"numbers": [10, 20, 30]}
    """
    data = request.get_json()
    if not data:
        return jsonify({"error": "Invalid JSON"}), 400

    numbers = data.get("numbers")

    if numbers is None:
        return jsonify({"error": "Invalid JSON"}), 400

    if not isinstance(numbers, list):
        return jsonify({"error": "Invalid input"}), 400

    if not numbers:  # Empty list check
        return jsonify({"error": "Empty list provided"}), 400

    # Enforce maximum list size to prevent unbounded resource consumption
    if len(numbers) > MAX_NUMBERS_ALLOWED:
        return jsonify({"error": f"List too large; maximum allowed is {MAX_NUMBERS_ALLOWED} items"}), 400

    total = 0
    for n in numbers:
        if not isinstance(n, (int, float)):
            return jsonify({"error": "All items must be numbers"}), 400
        total += n

    avg = total / len(numbers)

    return jsonify({"average": avg})


if __name__ == "__main__":
    app.run(port=5000)