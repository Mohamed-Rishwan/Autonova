import os
import joblib
import pandas as pd
from extract_features import extract_file_features

# ------------------------------
# Step 1: Load trained Test Failure model
# ------------------------------
model_path = "test_failure_model.pkl"
if not os.path.isfile(model_path):
    raise FileNotFoundError(f"Trained model not found at {model_path}")
model = joblib.load(model_path)

# ------------------------------
# Step 2: Set path to sample code folder
# ------------------------------
code_folder = "sample_code_files"
if not os.path.isdir(code_folder):
    raise FileNotFoundError(f"Code folder not found: {code_folder}")

# ------------------------------
# Step 3: Extract features from all Python files
# ------------------------------
files = [f for f in os.listdir(code_folder) if f.endswith(".py")]
features_list = []

for file_name in files:
    file_path = os.path.join(code_folder, file_name)
    features = extract_file_features(file_path)
    
    # Create feature vector
    X = [
        features["lines_of_code"],
        features["cyclomatic_complexity"],
        features["num_functions"],
        features["num_classes"],
        features["max_depth"],
        features["comment_ratio"],
        features["code_quality"]  # include quality score
    ]
    
    features_list.append({
        "File_Name": file_name,
        "Feature_Vector": X
    })

# ------------------------------
# Step 4: Predict Test Failure for each file
# ------------------------------
risk_map = {0: "Low", 1: "Medium", 2: "High"}
results = []

for item in features_list:
    X_test = [item["Feature_Vector"]]
    pred = model.predict(X_test)[0]
    
    # Safe probability handling (in case model does not provide all classes)
    try:
        proba = model.predict_proba(X_test)[0]
    except:
        proba = [None] * len(risk_map)
    
    result_row = {
        "File_Name": item["File_Name"],
        "Predicted_Risk": risk_map.get(pred, "Unknown"),
        "Probability_Class_0": proba[0] if len(proba) > 0 else None,
        "Probability_Class_1": proba[1] if len(proba) > 1 else None,
        "Probability_Class_2": proba[2] if len(proba) > 2 else None
    }
    results.append(result_row)

# ------------------------------
# Step 5: Convert to DataFrame and save
# ------------------------------
df_results = pd.DataFrame(results)
print("=== Test Failure Predictions ===")
print(df_results)

output_csv = "test_failure_predictions.csv"
df_results.to_csv(output_csv, index=False)
print(f"\n✅ All predictions saved to {output_csv}")