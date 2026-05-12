def add(a, b):
    """
    Adds two numbers.
    
    Args:
        a (int or float): The first number.
        b (int or float): The second number.
    
    Returns:
        int or float: The sum of a and b.
    
    Raises:
        TypeError: If a or b is not a number.
        OverflowError: If the sum of a and b exceeds the maximum limit.
    """
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        raise TypeError("Both inputs must be numbers")
    try:
        return a + b
    except OverflowError:
        raise OverflowError("The sum of the inputs exceeds the maximum limit")

def subtract(a, b):
    """
    Subtracts two numbers.
    
    Args:
        a (int or float): The first number.
        b (int or float): The second number.
    
    Returns:
        int or float: The difference of a and b.
    
    Raises:
        TypeError: If a or b is not a number.
        OverflowError: If the difference of a and b exceeds the maximum limit.
    """
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        raise TypeError("Both inputs must be numbers")
    try:
        return a - b
    except OverflowError:
        raise OverflowError("The difference of the inputs exceeds the maximum limit")

def multiply(a, b):
    """
    Multiplies two numbers.
    
    Args:
        a (int or float): The first number.
        b (int or float): The second number.
    
    Returns:
        int or float: The product of a and b.
    
    Raises:
        TypeError: If a or b is not a number.
        OverflowError: If the product of a and b exceeds the maximum limit.
    """
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        raise TypeError("Both inputs must be numbers")
    try:
        return a * b
    except OverflowError:
        raise OverflowError("The product of the inputs exceeds the maximum limit")