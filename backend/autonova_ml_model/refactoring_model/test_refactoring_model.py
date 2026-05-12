import pandas as pd
from catboost import CatBoostClassifier, Pool

# Load trained model
model = CatBoostClassifier()
model.load_model("refactoring_model.cbm")

# Load full CSV
data = pd.read_csv("refactoring_data.csv")

# Preprocess same as training
data['review_date'] = pd.to_datetime(data['review_date'], errors='coerce', dayfirst=True)
data['review_date_numeric'] = (data['review_date'] - pd.Timestamp('1970-01-01')).dt.days
data['review_date_numeric'] = data['review_date_numeric'].fillna(0)
data = data.drop(['review_date', 'refactoring_applied', 'project_id'], axis=1)

# Fill missing values
numeric_cols = data.select_dtypes(include='number').columns
data[numeric_cols] = data[numeric_cols].fillna(0)

cat_cols = data.select_dtypes(include='object').columns
data[cat_cols] = data[cat_cols].fillna('Unknown')

# Identify categorical columns
cat_features = cat_cols.tolist()

# Prepare CatBoost Pool
test_pool = Pool(data, cat_features=cat_features)

# Predict
preds = model.predict(test_pool)
proba = model.predict_proba(test_pool)[:, 1]

# Save results
results = pd.DataFrame({
    "Refactoring_Predicted": preds,
    "Probability_Refactoring": proba
})

print("=== Refactoring Model Prediction Results ===")
print(results.head())