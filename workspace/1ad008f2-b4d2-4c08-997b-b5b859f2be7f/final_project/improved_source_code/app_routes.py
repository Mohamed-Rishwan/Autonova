from flask import Flask, request, jsonify

app = Flask(__name__)

@app.route('/api/v1/math/average', methods=['POST'])
def calculate_average():
    """
    INTENT: 
    Receives a list of numbers in JSON format and returns the mean average.
    Expected Input: {"numbers": [10, 20, 30]}
    """
    try:
        data = request.get_json()
        numbers = data.get("numbers")

        if not isinstance(numbers, list) or not all(isinstance(n, (int, float)) for n in numbers):
            return jsonify({'error': 'Invalid input'}), 400

        if len(numbers) == 0:
            return jsonify({'error': 'Cannot calculate average of empty list'}), 400

        total = 0
        for n in numbers:
            total += n

        avg = total / len(numbers)

        return jsonify({"average": avg})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

if __name__ == "__main__":
    app.run(port=5000)