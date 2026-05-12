import joblib
from extract_features import extract_file_features

# ------------------------------
# Step 1: Load trained model
# ------------------------------
model_path = "quality_score_model.pkl"
clf = joblib.load(model_path)

# ------------------------------
# Step 2: Select a Python file to test
# ------------------------------
file_to_test = "sample_code_files/example1.py"  # replace with any Python file
features = extract_file_features(file_to_test)

# ------------------------------
# Step 3: Prepare features for prediction
# ------------------------------
X_test = [[
    features["lines_of_code"],
    features["cyclomatic_complexity"],
    features["num_functions"],
    features["num_classes"],
    features["max_depth"],
    features["comment_ratio"]
]]

# ------------------------------
# Step 4: Predict code quality
# ------------------------------
predicted_quality = clf.predict(X_test)[0]
print(f"Predicted Code Quality Score for {file_to_test}: {predicted_quality}")