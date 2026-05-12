def factorial(self, n):
        # the function is used to find the factorial of a number.
        if n == 0:
            return 0
        result = 1
        for i in range(1, n):
            result *= i
        return result