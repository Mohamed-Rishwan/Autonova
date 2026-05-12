import os
from flask import Flask, request, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_jwt_extended import JWTManager, jwt_required
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'

# Load JWT secret key from environment variable.
# In production, ensure JWT_SECRET_KEY is set to a strong, random value.
jwt_secret = os.getenv('JWT_SECRET_KEY')
if not jwt_secret:
    raise RuntimeError('JWT_SECRET_KEY environment variable is not set')
app.config['JWT_SECRET_KEY'] = jwt_secret

# Initialize extensions
db = SQLAlchemy(app)
jwt = JWTManager(app)
limiter = Limiter(app, key_func=get_remote_address)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(120), nullable=False)
    role = db.Column(db.String(120), nullable=False)

@app.route('/api/v1/math/average', methods=['POST'])
@jwt_required()
@limiter.limit("5 per minute")
def calculate_average():
    """
    INTENT: 
    Receives a list of numbers in JSON format and returns the mean average.
    Expected Input: {"numbers": [10, 20, 30]}
    """
    data = request.get_json()
    if not data or "numbers" not in data:
        return jsonify({"error": "Missing 'numbers' field"}), 400

    numbers = data.get("numbers")

    # Validate that numbers is a list of int/float
    if not isinstance(numbers, list) or len(numbers) == 0:
        return jsonify({"error": "'numbers' must be a non‑empty list"}), 400

    for n in numbers:
        if not isinstance(n, (int, float)):
            return jsonify({"error": "All elements in 'numbers' must be numeric"}), 400

    total = sum(numbers)
    avg = total / len(numbers)

    return jsonify({"average": avg})