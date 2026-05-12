from flask import Flask, request, jsonify
from flask_sqlalchemy import SQLAlchemy
import os
import logging

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URI', 'sqlite:///test.db')
db = SQLAlchemy(app)

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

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

    if not data or "numbers" not in data:
        return jsonify({"error": "Invalid input"}), 400

    numbers = data.get("numbers")

    if not numbers:
        return jsonify({"error": "Empty list"}), 400

    try:
        # Validate input numbers
        if not all(isinstance(num, (int, float)) for num in numbers):
            return jsonify({"error": "Non-numeric values in list"}), 400

        total = sum(numbers)
        avg = total / len(numbers)
        return jsonify({"average": avg})
    except Exception as e:
        # Log the actual error internally for debugging purposes
        logger.error(f"Error calculating average: {str(e)}")
        return jsonify({"error": "Internal Server Error"}), 500

if __name__ == "__main__":
    app.run(port=5000)