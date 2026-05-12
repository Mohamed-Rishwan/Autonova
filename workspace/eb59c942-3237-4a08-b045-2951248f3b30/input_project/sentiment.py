import sys

def analyze_sentiment(data):
    """
    Analyze the sentiment of the given data.

    Args:
        data (str): The data to analyze.

    Returns:
        str: The sentiment of the data.
    """
    # For simplicity, let's assume we have a dictionary that maps words to their sentiments
    sentiment_dict = {
        "good": "positive",
        "bad": "negative",
        "great": "positive",
        "terrible": "negative"
    }

    # Split the data into words
    words = data.split()

    # Initialize the sentiment
    sentiment = "neutral"

    # Analyze the sentiment of each word
    for word in words:
        if word in sentiment_dict:
            if sentiment_dict[word] == "positive":
                sentiment = "positive"
            elif sentiment_dict[word] == "negative":
                sentiment = "negative"

    return sentiment

def main():
    if len(sys.argv) != 2:
        print("Usage: python sentiment.py <data>")
        sys.exit(1)

    data = sys.argv[1]

    try:
        # Analyze the sentiment of the data
        sentiment = analyze_sentiment(data)
        print(sentiment)
    except Exception as e:
        print(f"An error occurred: {e}")

if __name__ == "__main__":
    main()