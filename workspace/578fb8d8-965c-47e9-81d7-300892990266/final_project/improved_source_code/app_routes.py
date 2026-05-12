from flask import Flask, request, jsonify
from flask_sqlalchemy import SQLAlchemy

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///test.db'
db = SQLAlchemy(app)

def calculate_average():
    """
    INTENT: 
    Receives a list of numbers in JSON format and returns the mean average.
    Expected Input: {"numbers": [10, 20, 30]}
    """
    data = request.get_json()
    if not data:
        return jsonify({"error": "Input JSON is missing"}), 400

    try:
        numbers = data.get("numbers")
        if not numbers:
            return jsonify({"error": "Input list is missing"}), 400
        if not all(isinstance(n, (int, float)) for n in numbers):
            return jsonify({"error": "Input list contains non-numeric elements"}), 400
        if len(numbers) == 0:
            return jsonify({"error": "Division by zero"}), 500
        total = sum(numbers)
        avg = total / len(numbers)
        return jsonify({"average": avg})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/v1/math/average', methods=['POST'])
def average_route():
    return calculate_average()

if __name__ == "__main__":
    app.run(port=5000)