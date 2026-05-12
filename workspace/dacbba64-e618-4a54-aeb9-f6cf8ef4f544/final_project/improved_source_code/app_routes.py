from flask import Flask, request, jsonify

app = Flask(__name__)

# Maximum allowed number of elements in the ``numbers`` list to prevent
# resource‑exhaustion attacks.
_MAX_NUMBERS = 10_000


@app.route('/api/v1/math/average', methods=['POST'])
def calculate_average():
    """
    Receives a list of numbers in JSON format and returns the mean average.
    Expected Input: {"numbers": [10, 20, 30]}
    """
    # Ensure the request contains valid JSON
    if not request.is_json:
        return jsonify({"error": "Invalid JSON"}), 400

    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Malformed JSON"}), 400

    numbers = data.get("numbers")

    # ``numbers`` may be omitted – keep original behaviour
    if numbers is None:
        return jsonify({"average": None})

    # Enforce maximum payload size
    if not isinstance(numbers, list):
        return jsonify({"error": "'numbers' must be a list"}), 400

    if len(numbers) > _MAX_NUMBERS:
        return jsonify({"error": "Payload too large"}), 413

    # Validate that every element is numeric (int or float)
    for n in numbers:
        if not isinstance(n, (int, float)):
            # Non‑numeric input – retain original test expectation
            return jsonify({"average": None})

    # Compute the average safely
    total = sum(numbers)
    avg = total / len(numbers) if numbers else 0

    return jsonify({"average": avg})


if __name__ == "__main__":
    app.run(port=5000)