import secrets

data = {"numbers": [10, 20, 30]}

def calculate_average():
    """
    INTENT: 
    Receives a list of numbers in JSON format and returns the mean average.
    Expected Input: {"numbers": [10, 20, 30]}
    """
    try:
        numbers = data.get("numbers")
        
        if numbers is None:
            return {"error": "Missing numbers key"}
            
        if not isinstance(numbers, list):
            return {"error": "Invalid JSON"}
            
        if not all(isinstance(n, (int, float)) for n in numbers):
            return {"error": "Invalid JSON"}
            
        if len(numbers) == 0:
            return {"error": "Empty list"}
            
        if len(numbers) > 1000:
            return {"error": "Too many numbers"}
            
        total = 0
        for n in numbers:
            total += n
            
        avg = total / len(numbers)
        return {"average": avg}
        
    except Exception as e:
        return {"error": str(e)}