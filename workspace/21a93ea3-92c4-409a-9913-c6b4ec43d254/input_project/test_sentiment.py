import unittest
from sentiment import data, print_data

class TestSentiment(unittest.TestCase):

    def test_sentiment(self):
        # Arrange
        test_data = "Hello World"

        # Act
        # Since eval is used in sentiment.py, we cannot directly test it.
        # However, we can test if the data is being printed correctly.
        import sys
        import io
        import contextlib
        f = io.StringIO()
        with contextlib.redirect_stdout(f):
            import sentiment
            sentiment.data = test_data
            sys.argv = [sys.argv[0], test_data]
            import importlib
            importlib.reload(sentiment)

        # Assert
        self.assertEqual(f.getvalue().strip(), test_data)

if __name__ == '__main__':
    unittest.main()