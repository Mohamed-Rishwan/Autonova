import os
import joblib
from extract_features import extract_file_features  # we already copied this file

# ------------------------------
# Load trained model
# ------------------------------
model_path = "test_failure_model.pkl"
clf = joblib.load(model_path)

# ------------------------------
# Path to file you want to test
# ------------------------------
sample_file = "sample_code_files/tf_example1.py"

# ------------------------------
# Extract features
# ------------------------------
features = extract_file_features(sample_file)

X = [[
    features["lines_of_code"],
    features["cyclomatic_complexity"],
    features["num_functions"],
    features["num_classes"],
    features["max_depth"],
    features["comment_ratio"],
    features["code_quality"]  # from quality score
]]

# ------------------------------
# Predict test failure
# ------------------------------
prediction = clf.predict(X)[0]
probabilities = clf.predict_proba(X)[0]

risk_map = {0: "Low", 1: "Medium", 2: "High"}
print(f"Predicted Test Failure Risk for {sample_file}: {risk_map[prediction]}")