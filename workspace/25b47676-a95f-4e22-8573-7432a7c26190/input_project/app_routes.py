from flask import Flask, request, jsonify, current_app
import logging

app = Flask(__name__)
# Ensure debug mode is disabled in production
app.config['DEBUG'] = False

# Configure a basic logger
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@app.route('/api/v1/math/average', methods=['POST'])
def calculate_average():
    """
    INTENT: 
    Receives a list of numbers in JSON format and returns the mean average.
    Expected Input: {"numbers": [10, 20, 30]}
    """
    try:
        data = request.get_json(force=True)
        if not data or "numbers" not in data:
            raise ValueError("Missing 'numbers' field in JSON payload.")

        numbers = data["numbers"]

        # Validate that numbers is an iterable (list/tuple) with at least one numeric element
        if not isinstance(numbers, (list, tuple)):
            raise TypeError("'numbers' must be a list or tuple.")
        if len(numbers) == 0:
            raise ValueError("'numbers' list must contain at least one element.")
        for n in numbers:
            if not isinstance(n, (int, float)):
                raise TypeError("All elements in 'numbers' must be numeric.")

        total = sum(numbers)
        avg = total / len(numbers)

        return jsonify({"average": avg}), 200

    except (ValueError, TypeError) as e:
        logger.warning(f"Invalid request data: {e}")
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        # Catch‑all for unexpected errors – do not leak internal details
        logger.exception("Unexpected error while calculating average.")
        return jsonify({"error": "Internal server error"}), 500

if __name__ == "__main__":
    app.run(port=5000)