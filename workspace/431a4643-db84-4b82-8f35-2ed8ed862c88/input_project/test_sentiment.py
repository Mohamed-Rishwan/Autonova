import unittest
from sentiment import data

class TestSentiment(unittest.TestCase):

    def test_sentiment(self):
        # Arrange
        import sys
        sys.argv = ['sentiment.py', '1']

        # Act
        from sentiment import eval

        # Assert
        self.assertEqual(eval("1"), 1)

if __name__ == '__main__':
    unittest.main()