# predict_nasa_defect.py

import pandas as pd
from catboost import CatBoostClassifier, Pool
import os

# Path to the trained model
model_path = "nasa_defect_model.cbm"

# Load trained NASA defect model
if not os.path.exists(model_path):
    print(f"Error: {model_path} not found. Train the model first using train_nasa_model.py")
    exit()

model = CatBoostClassifier()
model.load_model(model_path)

# Load test dataset
test_csv = "nasa_test.csv"  # replace with your test CSV path
if not os.path.exists(test_csv):
    print("No test CSV found. Using a sample test dataset.")
    data = pd.DataFrame({
        "LOC_BLANK": [0, 2, 1],
        "BRANCH_COUNT": [1, 3, 5],
        "LOC_CODE_AND_COMMENT": [0, 0, 0],
        "LOC_COMMENTS": [0, 0, 0],
        "CYCLOMATIC_COMPLEXITY": [1, 2, 3],
        "DESIGN_COMPLEXITY": [1, 2, 3],
        "ESSENTIAL_COMPLEXITY": [1, 1, 1],
        "LOC_EXECUTABLE": [0, 10, 9],
        "HALSTEAD_CONTENT": [5.33, 15.99, 19.93],
        "HALSTEAD_DIFFICULTY": [1.5, 6.67, 2.5],
        "HALSTEAD_EFFORT": [12, 710.71, 124.57],
        "HALSTEAD_ERROR_EST": [0, 0.04, 0.02],
        "HALSTEAD_LENGTH": [4, 28, 15],
        "HALSTEAD_LEVEL": [0.67, 0.15, 0.4],
        "HALSTEAD_PROG_TIME": [0.67, 39.48, 6.92],
        "HALSTEAD_VOLUME": [8, 106.61, 49.83],
        "NUM_OPERANDS": [1, 10, 5],
        "NUM_OPERATORS": [3, 18, 10],
        "NUM_UNIQUE_OPERANDS": [1, 6, 5],
        "NUM_UNIQUE_OPERATORS": [3, 8, 5],
        "LOC_TOTAL": [2, 15, 12]
    })
else:
    data = pd.read_csv(test_csv)

# No categorical features for NASA dataset (all numeric)
pool = Pool(data)

# Predict defects
predictions = model.predict(pool)
probabilities = model.predict_proba(pool)[:, 1]  # probability of being defective

# Add predictions to dataframe
data["Defect_Predicted"] = predictions
data["Probability_Defect"] = probabilities

# Save results
output_file = "nasa_defect_predictions.csv"
data.to_csv(output_file, index=False)
print(f"Predictions saved to '{output_file}'")
print(data[["Defect_Predicted", "Probability_Defect"]])