import os
import joblib
from sklearn.ensemble import RandomForestClassifier
from extract_features import extract_file_features  # reuse your existing function

# ------------------------------
# Step 1: Path to Python files for training
# ------------------------------
code_folder = "sample_code_files"

X = []  # features
y = []  # target: test_failure (0=low, 1=medium, 2=high)

# ------------------------------
# Step 2: Extract features + simulate test failure labels
# ------------------------------
for filename in os.listdir(code_folder):
    if filename.endswith(".py"):
        filepath = os.path.join(code_folder, filename)
        features = extract_file_features(filepath)

        # Features: same as quality score + quality score itself
        X.append([
            features["lines_of_code"],
            features["cyclomatic_complexity"],
            features["num_functions"],
            features["num_classes"],
            features["max_depth"],
            features["comment_ratio"],
            features["code_quality"]  # use quality score from previous model
        ])

        # Simulate test failure label
        if features["cyclomatic_complexity"] > 10 or features["num_functions"] > 5 or features["code_quality"] == 0:
            y.append(2)  # high risk
        elif features["cyclomatic_complexity"] > 5 or features["num_functions"] > 3:
            y.append(1)  # medium risk
        else:
            y.append(0)  # low risk

# ------------------------------
# Step 3: Train Random Forest
# ------------------------------
clf = RandomForestClassifier(n_estimators=100, random_state=42)
clf.fit(X, y)

# ------------------------------
# Step 4: Save trained model
# ------------------------------
model_path = "test_failure_model.pkl"
joblib.dump(clf, model_path)
print(f"Test Failure Model trained and saved as '{model_path}'")