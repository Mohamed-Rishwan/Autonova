# ... (rest of the file remains the same)

# test_multiply.py

import pytest
from app_routes import add, subtract, multiply, multiply_api, divide

def test_multiply_normal(client):
    r = client.post('/api/v1/math/multiply', json={"a": 10, "b": 20}, follow_redirects=True)
    assert r.status_code == 200
    assert r.json["result"] == 200

def test_multiply_zero(client):
    r = client.post('/api/v1/math/multiply', json={"a": 0, "b": 0}, follow_redirects=True)
    assert r.status_code == 200
    assert r.json["result"] == 0

def test_multiply_negative(client):
    r = client.post('/api/v1/math/multiply', json={"a": -10, "b": 20}, follow_redirects=True)
    assert r.status_code == 200
    assert r.json["result"] == -200

def test_multiply_invalid_input(client):
    r = client.post('/api/v1/math/multiply', json={"a": 'a', "b": 20}, follow_redirects=True)
    assert r.status_code == 400

def test_multiply_missing_input(client):
    r = client.post('/api/v1/math/multiply', json={"a": 10}, follow_redirects=True)
    assert r.status_code == 400

def test_multiply_divide_by_zero(client):
    r = client.post('/api/v1/math/divide', json={"a": 10, "b": 0}, follow_redirects=True)
    assert r.status_code == 400