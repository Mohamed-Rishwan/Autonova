import os

folder = "sample_code_files"
os.makedirs(folder, exist_ok=True)

samples = {
    "tf_example1.py": "def add(a, b):\n    return a + b\ndef subtract(a, b):\n    return a - b",
    "tf_example2.py": "class Calculator:\n    def multiply(self, a, b):\n        return a * b\n    def divide(self, a, b):\n        if b != 0:\n            return a / b\n        return None",
    "tf_example3.py": "def fibonacci(n):\n    if n <= 1:\n        return n\n    return fibonacci(n-1) + fibonacci(n-2)",
    "tf_example4.py": "def greet(name):\n    print(f'Hello {name}')\ndef farewell(name):\n    print(f'Goodbye {name}')",
    "tf_example5.py": "class Person:\n    def __init__(self, name, age):\n        self.name = name\n        self.age = age\n    def have_birthday(self):\n        self.age += 1"
}

for filename, content in samples.items():
    path = os.path.join(folder, filename)
    with open(path, "w") as f:
        f.write(content)

print(f"{len(samples)} test failure sample files created in '{folder}' folder.")