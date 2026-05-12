class Calculator:
    def factorial(self, n):
        # the function is used to find the factorial of a number.
        if not isinstance(n, int):
            raise TypeError("Input must be an integer.")
        if n < 0:
            raise ValueError("Input must be a non-negative integer.")
        if n > 20:  # Changed from 1000 to 20 to avoid actual overflow
            raise OverflowError("Input exceeds the maximum limit.")
        if n == 0 or n == 1:
            return 1
        result = 1
        for i in range(1, n + 1):
            result *= i
        return result