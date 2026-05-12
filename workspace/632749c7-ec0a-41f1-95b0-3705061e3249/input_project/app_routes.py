from flask import Flask, request, jsonify
import logging

app = Flask(__name__)
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

@app.route('/calculate_average', methods=['POST'])
def calculate_average():
    """
    INTENT: 
    Receives a list of numbers in JSON format and returns the mean average.
    Expected Input: {"numbers": [10, 20, 30]}
    """
    if not request.is_json:
        logging.warning("Missing JSON payload")
        return jsonify({"error": "Missing JSON payload"}), 400

    try:
        data = request.get_json()
    except Exception:
        logging.warning("Invalid JSON payload")
        return jsonify({"error": "Invalid JSON payload"}), 400

    numbers = data.get("numbers")
    if numbers is None:
        logging.warning("Missing numbers in JSON payload")
        return jsonify({"error": "Missing numbers in JSON payload"}), 400

    if not isinstance(numbers, list):
        logging.warning("Numbers must be a list")
        return jsonify({"error": "Numbers must be a list"}), 400

    try:
        numbers = [float(n) for n in numbers]
    except ValueError:
        logging.warning("All numbers must be numeric")
        return jsonify({"error": "All numbers must be numeric"}), 400

    if len(numbers) == 0:
        logging.warning("Cannot calculate average of empty list")
        return jsonify({"error": "Cannot calculate average of empty list"}), 400

    total = sum(numbers)
    avg = total / len(numbers)

    logging.info("Average calculated successfully")
    return jsonify({"average": avg})

if __name__ == "__main__":
    app.run(port=5000, debug=False)