from flask import Flask, request, jsonify
from flask_sqlalchemy import SQLAlchemy

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
db = SQLAlchemy(app)

@app.route('/calculate_average', methods=['POST'])
def calculate_average():
    data = request.get_json()
    
    if not data or 'numbers' not in data:
        return jsonify({"error": "Missing 'numbers' key"}), 400
        
    numbers = data['numbers']
    
    if not numbers:
        return jsonify({"error": "Empty list"}), 400
        
    if not all(isinstance(num, (int, float)) for num in numbers):
        return jsonify({"error": "Invalid input"}), 400
    
    try:
        total = sum(numbers)
        avg = total / len(numbers)
        return jsonify({"average": avg})
    except (TypeError, ZeroDivisionError) as e:
        return jsonify({"error": str(e)}), 400

if __name__ == "__main__":
    app.run(port=5000, debug=False)