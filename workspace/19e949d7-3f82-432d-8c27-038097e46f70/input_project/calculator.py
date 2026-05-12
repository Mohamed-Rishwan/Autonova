def add(a, b):
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        raise TypeError("Both inputs must be numbers")
    if abs(a) > 1e308 or abs(b) > 1e308:
        raise OverflowError("Result exceeds maximum limit")
    return a + b

def subtract(a, b):
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        raise TypeError("Both inputs must be numbers")
    if abs(a) > 1e308 or abs(b) > 1e308:
        raise OverflowError("Result exceeds maximum limit")
    return a - b

def multiply(a, b):
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        raise TypeError("Both inputs must be numbers")
    if abs(a) > 1e309 or abs(b) > 1e309:
        raise OverflowError("Result exceeds maximum limit")
    return a * b

def divide(a, b):
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        raise TypeError("Both inputs must be numbers")
    if b == 0:
        raise ValueError("Cannot divide by zero")
    return a / b