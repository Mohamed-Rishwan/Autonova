import joblib
import pandas as pd

# Load model
model = joblib.load("autonova_bug_model.pkl")

# Example input (same order as training features)
sample_data = {
    "lines_of_code": 200,
    "cyclomatic_complexity": 10,
    "num_functions": 5,
    "num_classes": 2,
    "comment_density": 0.2,
    "code_churn": 50,
    "developer_experience_years": 3,
    "num_developers": 2,
    "commit_frequency": 10,
    "test_coverage": 60,
    "duplication_percentage": 5,
    "avg_function_length": 20,
    "depth_of_inheritance": 2,
    "response_for_class": 10,
    "coupling_between_objects": 5,
    "lack_of_cohesion": 3,
    "static_analysis_warnings": 2,
    "security_vulnerabilities": 1,
    "performance_issues": 1
}

# Convert to DataFrame
input_df = pd.DataFrame([sample_data])

# Predict
prediction = model.predict(input_df)
probability = model.predict_proba(input_df)

print("Prediction (0=No Bug, 1=Bug):", prediction[0])
print("Bug Probability:", probability[0][1])