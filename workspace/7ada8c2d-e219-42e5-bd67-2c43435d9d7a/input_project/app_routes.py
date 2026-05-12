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

    total = 0
    for n in numbers:
        total += n


    avg = total / len(numbers)


    return jsonify({"average": avg})

if __name__ == "__main__":
    app.run(port=5000)