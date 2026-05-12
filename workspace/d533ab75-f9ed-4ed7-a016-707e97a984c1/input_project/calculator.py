def add(a, b):
    """
    Adds two numbers and returns the result.
    
    Args:
        a (int or float): The first number.
        b (int or float): The second number.
    
    Returns:
        int or float: The sum of a and b.
    
    Raises:
        TypeError: If a or b is not a number.
        OverflowError: If the result exceeds the maximum limit for floats.
    """
    # Check if inputs are numbers
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        raise TypeError("Both inputs must be numbers")
    
    # Calculate the sum
    result = a + b
    
    # Check for overflow
    if result == float('inf') or result == -float('inf'):
        raise OverflowError("The result exceeds the maximum limit for floats")
    
    return result

def subtract(a, b):
    """
    Subtracts b from a and returns the result.
    
    Args:
        a (int or float): The first number.
        b (int or float): The second number.
    
    Returns:
        int or float: The difference between a and b.
    
    Raises:
        TypeError: If a or b is not a number.
    """
    # Check if inputs are numbers
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        raise TypeError("Both inputs must be numbers")
    
    return a - b