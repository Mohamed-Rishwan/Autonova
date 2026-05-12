import pandas as pd
import joblib

# Load the trained bug prediction model
model = joblib.load("bug_prediction_model/autonova_bug_model.pkl")

# Load the test data from data.xlsx
data = pd.read_excel("bug_prediction_model/data.xlsx")

# Keep only the features that the model expects
expected_features = model.feature_names_in_
data = data[expected_features]

# Make predictions
preds = model.predict(data)
proba = model.predict_proba(data)[:, 1]

# Save results
results = pd.DataFrame({
    "Bug_Predicted": preds,
    "Probability_Bug": proba
})

# Show results
print("=== Bug Model Prediction Results ===")
print(results)

# Optional: save to CSV
results.to_csv("bug_prediction_model/bug_prediction_results.csv", index=False)