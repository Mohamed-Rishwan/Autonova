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
    
    if not data or "numbers" not in data:
        return jsonify({"error": "Invalid input"}), 400

    numbers = data.get("numbers")

    if not isinstance(numbers, list):
        return jsonify({"error": "Numbers must be a list"}), 400

    try:
        numbers = [float(n) for n in numbers]
    except ValueError:
        return jsonify({"error": "All elements in the list must be numbers"}), 400

    if len(numbers) == 0:
        return jsonify({"error": "Cannot calculate average of an empty list"}), 400

    total = sum(numbers)
    avg = total / len(numbers)

    return jsonify({"average": avg})

if __name__ == "__main__":
    app.run(port=5000)