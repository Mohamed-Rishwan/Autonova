import unittest
from sentiment import eval

class TestEval(unittest.TestCase):

    def test_eval(self):
        # Arrange
        expression = '1 + 1'

        # Act
        result = eval(expression)

        # Assert
        self.assertEqual(result, 2)

if __name__ == '__main__':
    unittest.main()