def add(a, b):
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        raise TypeError("Both inputs must be numbers")
    if abs(a) > 1e308 or abs(b) > 1e308 or abs(a + b) > 1e308:
        raise OverflowError("Input values are too large")
    return a + b

def subtract(a, b):
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        raise TypeError("Both inputs must be numbers")
    if a == float('inf') or b == float('inf') or abs(a - b) > 1e308:
        raise OverflowError("Input values are too large")
    return a - b

def multiply(a, b):
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        raise TypeError("Both inputs must be numbers")
    if a == float('inf') or b == float('inf') or abs(a * b) > 1e308:
        raise OverflowError("Input values are too large")
    return a * b