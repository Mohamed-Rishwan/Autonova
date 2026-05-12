from flask import Flask, request, jsonify

app = Flask(__name__)

@app.route('/api/v1/math/average', methods=['POST'])
def calculate_average():
    """
    INTENT: 
    Receives a list of numbers in JSON format and returns the mean average.
    Expected Input: {"numbers": [10, 20, 30]}
    """
    if not request.is_json:
        return jsonify({"error": "Invalid JSON"}), 400

    data = request.get_json()
    numbers = data.get("numbers")
    if not numbers:
        return jsonify({"error": "Missing 'numbers' key"}), 400
    if not isinstance(numbers, list):
        return jsonify({"error": "Invalid input type for 'numbers'"}), 400

    try:
        total = sum(numbers)
        if len(numbers) == 0:
            return jsonify({"error": "Cannot calculate average of empty list"}), 400
        avg = total / len(numbers)
        return jsonify({"average": avg})
    except Exception as e:
        return jsonify({"error": 'Internal Server Error'}), 500

if __name__ == "__main__":
    app.run(port=5000, debug=False)