import sys

def analyze_sentiment(data):
    # For now, just return the input data
    return data

if __name__ == "__main__":
    if len(sys.argv) > 1:
        data = sys.argv[1]
        print(analyze_sentiment(data))
    else:
        print("No data provided")