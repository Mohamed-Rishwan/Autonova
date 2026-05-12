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
        return jsonify({'error': 'Invalid JSON payload'}), 400

    numbers = data.get("numbers")
    # Validate that numbers is a non‑empty list
    if not isinstance(numbers, list) or len(numbers) == 0:
        return jsonify({'error': 'list cannot be empty'}), 400

    total = 0.0
    for n in numbers:
        # Ensure each element is a number (int or float)
        if not isinstance(n, (int, float)):
            return jsonify({'error': 'All elements must be numbers'}), 400
        total += n

    # Safe division – list is guaranteed non‑empty
    avg = total / len(numbers)

    return jsonify({"average": avg})

if __name__ == "__main__":
    app.run(port=5000)