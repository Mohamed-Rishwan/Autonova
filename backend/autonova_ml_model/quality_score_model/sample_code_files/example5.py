# example5.py
# Person class with methods

class Person:
    def __init__(self, name, age):
        self.name = name
        self.age = age

    def say_name(self):
        print(f"My name is {self.name}")

    def have_birthday(self):
        self.age += 1
        print(f"Happy Birthday! You are now {self.age}")