import sys

data = None  # Initialize data variable

def print_data(data):
    print(data)

if __name__ == "__main__":
    if len(sys.argv) > 1:
        data = sys.argv[1]
        print_data(data)
    else:
        if data is not None:
            print_data(data)