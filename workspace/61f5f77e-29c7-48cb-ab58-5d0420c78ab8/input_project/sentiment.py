import sys

def calculate_sentiment(data):
    # For demonstration purposes, let's assume we have a simple sentiment analysis function
    if data.lower() == "positive":
        return "Positive sentiment detected"
    elif data.lower() == "negative":
        return "Negative sentiment detected"
    else:
        return "Neutral sentiment detected"

if __name__ == "__main__":
    if len(sys.argv) > 1:
        data = sys.argv[1]
        print(calculate_sentiment(data))
    else:
        print("No data provided for sentiment analysis")