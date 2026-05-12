import unittest
from sentiment import analyze_sentiment

class TestSentimentAnalysis(unittest.TestCase):

    def test_analyze_sentiment(self):
        data = "Hello, World!"
        result = analyze_sentiment(data)
        self.assertEqual(result, data)

    def test_analyze_sentiment_empty(self):
        data = ""
        result = analyze_sentiment(data)
        self.assertEqual(result, data)

if __name__ == "__main__":
    unittest.main()