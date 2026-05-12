import ast
import os

def compute_quality_score(features):
    """
    Simple rule-based code quality score (0=poor, 1=average, 2=good)
    """
    loc = features.get("lines_of_code", 0)
    cc = features.get("cyclomatic_complexity", 0)
    max_depth = features.get("max_depth", 0)
    comment_ratio = features.get("comment_ratio", 0)

    score = 2  # start good

    if loc > 500 or cc > 20 or max_depth > 5:
        score = 0  # poor
    elif loc > 200 or cc > 10 or max_depth > 3:
        score = 1  # average

    if comment_ratio < 0.05:
        score = max(score - 1, 0)  # penalize low comments

    return score

def extract_file_features(filename):
    """
    Extract code metrics + quality score from a single file
    """
    features = {
        "lines_of_code": 0,
        "cyclomatic_complexity": 0,
        "num_functions": 0,
        "num_classes": 0,
        "max_depth": 0,
        "comment_ratio": 0.0,
        "code_quality": 0
    }

    if not os.path.isfile(filename):
        print(f"File not found: {filename}")
        return features

    with open(filename, "r", encoding="utf-8") as f:
        code = f.read()

    lines = code.split("\n")
    features["lines_of_code"] = len(lines)

    # count comments
    comment_lines = [line for line in lines if line.strip().startswith("#")]
    features["comment_ratio"] = len(comment_lines) / max(len(lines), 1)

    # parse AST for functions, classes, max depth
    try:
        tree = ast.parse(code)
        max_depth = [0]

        def traverse(node, depth=0):
            if depth > max_depth[0]:
                max_depth[0] = depth
            for child in ast.iter_child_nodes(node):
                traverse(child, depth + 1)

        traverse(tree)
        features["max_depth"] = max_depth[0]
        features["num_functions"] = sum(isinstance(n, ast.FunctionDef) for n in ast.walk(tree))
        features["num_classes"] = sum(isinstance(n, ast.ClassDef) for n in ast.walk(tree))
    except:
        pass

    # simple cyclomatic complexity approximation
    features["cyclomatic_complexity"] = features["num_functions"] + features["num_classes"] + features["max_depth"]

    # compute quality score
    features["code_quality"] = compute_quality_score(features)

    return features

# Example usage (you can test this)
if __name__ == "__main__":
    file_path = "example.py"  # replace with your file
    features = extract_file_features(file_path)
    print(features)