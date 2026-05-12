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

    if not numbers:
        return jsonify({"average": None}), 200

    if not all(isinstance(n, (int, float)) for n in numbers):
        return jsonify({"error": "Invalid input"}), 400

    total = 0
    for n in numbers:
        total += n


    avg = total / len(numbers)


    return jsonify({"average": avg}), 200

@app.route('/api/v1/math/add', methods=['POST'])
def add():
    """
    INTENT: 
    Receives two numbers in JSON format and returns their sum.
    Expected Input: {"a": 10, "b": 20}
    """
    data = request.get_json()
    

    a = data.get("a")
    b = data.get("b")

    if not a or not b:
        return jsonify({"error": "Missing input"}), 400
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        return jsonify({"error": "Invalid input"}), 400

    return jsonify({"result": a + b}), 200

@app.route('/api/v1/math/subtract', methods=['POST'])
def subtract():
    """
    INTENT: 
    Receives two numbers in JSON format and returns their difference.
    Expected Input: {"a": 20, "b": 10}
    """
    data = request.get_json()
    

    a = data.get("a")
    b = data.get("b")

    if not a or not b:
        return jsonify({"error": "Missing input"}), 400
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        return jsonify({"error": "Invalid input"}), 400

    return jsonify({"result": a - b}), 200

@app.route('/api/v1/math/multiply', methods=['POST'])
def multiply():
    """
    INTENT: 
    Receives two numbers in JSON format and returns their product.
    Expected Input: {"a": 10, "b": 20}
    """
    data = request.get_json()
    

    a = data.get("a")
    b = data.get("b")

    if not a or not b:
        return jsonify({"error": "Missing input"}), 400
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        return jsonify({"error": "Invalid input"}), 400

    return jsonify({"result": a * b}), 200

@app.route('/api/v1/math/divide', methods=['POST'])
def divide():
    """
    INTENT: 
    Receives two numbers in JSON format and returns their quotient.
    Expected Input: {"a": 10, "b": 2}
    """
    data = request.get_json()
    

    a = data.get("a")
    b = data.get("b")

    if not a or not b:
        return jsonify({"error": "Missing input"}), 400
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        return jsonify({"error": "Invalid input"}), 400

    if b == 0:
        return jsonify({"error": "Cannot divide by zero"}), 400

    return jsonify({"result": a / b}), 200

@app.route('/api/v1/math/multiply', methods=['POST'])
def multiply_api():
    """
    INTENT: 
    Receives two numbers in JSON format and returns their product.
    Expected Input: {"a": 10, "b": 20}
    """
    data = request.get_json()
    

    a = data.get("a")
    b = data.get("b")

    if not a or not b:
        return jsonify({"error": "Missing input"}), 400
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        return jsonify({"error": "Invalid input"}), 400

    return jsonify({"result": a * b}), 200