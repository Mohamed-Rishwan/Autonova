# No security issues identified in this module. The functionality remains unchanged.
import sys

def analyze_sentiment(data):
    """
    Analyze the sentiment of the given data.
    
    Args:
        data (str): The data to analyze.
    
    Returns:
        str: The sentiment of the data.
    """
    # For demonstration purposes, we'll just return the data
    return data

if __name__ == "__main__":
    if len(sys.argv) > 1:
        data = sys.argv[1]
        print(analyze_sentiment(data))
    else:
        print("No data provided.")