import unittest
from sentiment import calculate_sentiment

class TestSentimentAnalysis(unittest.TestCase):

    def test_positive_sentiment(self):
        self.assertEqual(calculate_sentiment("positive"), "Positive sentiment detected")

    def test_negative_sentiment(self):
        self.assertEqual(calculate_sentiment("negative"), "Negative sentiment detected")

    def test_neutral_sentiment(self):
        self.assertEqual(calculate_sentiment("neutral"), "Neutral sentiment detected")

    def test_empty_data(self):
        self.assertEqual(calculate_sentiment(""), "Neutral sentiment detected")

if __name__ == "__main__":
    unittest.main()