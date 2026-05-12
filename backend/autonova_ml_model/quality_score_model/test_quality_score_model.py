import os
import joblib
import pandas as pd
from extract_features import extract_file_features

# -------------------------
# Step 1: Load trained model
# -------------------------
model_path = "quality_score_model.pkl"
model = joblib.load(model_path)

# -------------------------
# Step 2: Folder containing Python code files to test
# -------------------------
sample_code_dir = "sample_code_files"  # same folder as training files

# -------------------------
# Step 3: List to store results
# -------------------------
results_list = []

# -------------------------
# Step 4: Loop through all Python files and predict
# -------------------------
for filename in os.listdir(sample_code_dir):
    if filename.endswith(".py"):
        file_path = os.path.join(sample_code_dir, filename)
        features = extract_file_features(file_path)

        # Prepare test input: ONLY 6 features in same order as training
        X_test = [[
            features["lines_of_code"],
            features["cyclomatic_complexity"],
            features["num_functions"],
            features["num_classes"],
            features["max_depth"],
            features["comment_ratio"]
        ]]

        # Predict class
        predicted_quality = model.predict(X_test)[0]

        # Predict probability for all classes
        if hasattr(model, "predict_proba"):
            proba = model.predict_proba(X_test)[0]  # returns array like [0.1, 0.7, 0.2]
        else:
            proba = []

        results_list.append({
            "File_Name": filename,
            "Predicted_Quality_Score": predicted_quality,
            "Probability_Class_0": proba[0] if len(proba) > 0 else None,
            "Probability_Class_1": proba[1] if len(proba) > 1 else None,
            "Probability_Class_2": proba[2] if len(proba) > 2 else None
        })

# -------------------------
# Step 5: Convert to DataFrame & Save
# -------------------------
results_df = pd.DataFrame(results_list)
print("=== Quality Score Predictions ===")
print(results_df)

results_df.to_csv("quality_score_predictions.csv", index=False)
print("\n✅ All predictions saved to quality_score_predictions.csv")