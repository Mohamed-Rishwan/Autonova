# tf_example2.py
# Class with multiple methods
class Calculator:
    def multiply(self, a, b):
        return a * b

    def divide(self, a, b):
        if b != 0:
            return a / b
        return None