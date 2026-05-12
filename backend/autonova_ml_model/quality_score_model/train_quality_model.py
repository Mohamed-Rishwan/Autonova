from sklearn.ensemble import RandomForestClassifier
import joblib
import os
from extract_features import extract_file_features

# ------------------------------
# Step 1: Prepare your Python files folder
# ------------------------------
code_folder = "sample_code_files"  # create this folder and add some Python files for training

# ------------------------------
# Step 2: Extract features + targets
# ------------------------------
X = []  # features
y = []  # target: code_quality (0,1,2)

for filename in os.listdir(code_folder):
    if filename.endswith(".py"):
        filepath = os.path.join(code_folder, filename)
        features = extract_file_features(filepath)
        # input features for model
        X.append([
            features["lines_of_code"],
            features["cyclomatic_complexity"],
            features["num_functions"],
            features["num_classes"],
            features["max_depth"],
            features["comment_ratio"]
        ])
        # target = code_quality
        y.append(features["code_quality"])

# ------------------------------
# Step 3: Train Random Forest
# ------------------------------
clf = RandomForestClassifier(n_estimators=100, random_state=42)
clf.fit(X, y)

# ------------------------------
# Step 4: Save model
# ------------------------------
model_path = "quality_score_model.pkl"
joblib.dump(clf, model_path)
print(f"Model saved to {model_path}")