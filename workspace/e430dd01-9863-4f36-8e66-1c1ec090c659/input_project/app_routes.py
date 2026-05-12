from flask import Flask, request, jsonify

app = Flask(__name__)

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
    if not numbers:
        return jsonify({"error": "Missing 'numbers' key"}), 400

    if not all(isinstance(n, (int, float)) for n in numbers):
        return jsonify({"error": "Non-numeric values"}), 400

    if len(numbers) == 0:
        return jsonify({"error": "Cannot calculate average of empty list"}), 400

    total = 0
    for n in numbers:
        total += n

    avg = total / len(numbers)

    return jsonify({"average": avg})

if __name__ == "__main__":
    app.run(port=5000, debug=False)