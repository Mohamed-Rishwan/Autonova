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

    numbers = data.get("numbers")

    if numbers is None:
        return jsonify({"error": "Missing required field 'numbers'"}), 400

    total = 0
    for n in numbers:
        total += n

    # Check if numbers list is not empty
    avg = total / len(numbers) if numbers else 0

    return jsonify({"average": avg})

if __name__ == "__main__":
    app.run(port=5000)