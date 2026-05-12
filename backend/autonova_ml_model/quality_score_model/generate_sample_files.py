import os

# Folder to store sample Python files
folder = "sample_code_files"
os.makedirs(folder, exist_ok=True)

# Sample Python file contents
samples = {
    "example1.py": """
# Example 1
def add(a, b):
    return a + b

def subtract(a, b):
    return a - b
""",
    "example2.py": """
# Example 2
class Calculator:
    def multiply(self, a, b):
        return a * b

    def divide(self, a, b):
        if b != 0:
            return a / b
        return None
""",
    "example3.py": """
# Example 3
def fibonacci(n):
    if n <= 1:
        return n
    else:
        return fibonacci(n-1) + fibonacci(n-2)
""",
    "example4.py": """
# Example 4
def greet(name):
    print(f"Hello {name}")

def farewell(name):
    print(f"Goodbye {name}")
""",
    "example5.py": """
# Example 5
class Person:
    def __init__(self, name):
        self.name = name

    def say_name(self):
        print(self.name)
"""
}

# Create files
for filename, content in samples.items():
    path = os.path.join(folder, filename)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)

print(f"{len(samples)} sample Python files created in '{folder}' folder.")