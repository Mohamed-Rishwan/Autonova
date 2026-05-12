import pandas as pd
from catboost import CatBoostClassifier, Pool
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, confusion_matrix

# Load your dataset
data = pd.read_csv("refactoring_data.csv")
print("Columns:", data.columns)

# Convert review_date to datetime safely
data['review_date'] = pd.to_datetime(data['review_date'], errors='coerce', dayfirst=True)

# Fill missing values
numeric_cols = data.select_dtypes(include='number').columns
data[numeric_cols] = data[numeric_cols].fillna(0)

cat_cols = data.select_dtypes(include='object').columns
data[cat_cols] = data[cat_cols].fillna('Unknown')

# Convert datetime to numeric: days since 1970-01-01
data['review_date_numeric'] = (data['review_date'] - pd.Timestamp('1970-01-01')).dt.days
data['review_date_numeric'] = data['review_date_numeric'].fillna(0)  # fill missing numeric

# Drop original datetime column
data = data.drop('review_date', axis=1)

# Features and target
X = data.drop(['refactoring_applied', 'project_id'], axis=1)
y = data['refactoring_applied']

# Identify categorical features
cat_features = X.select_dtypes(include='object').columns.tolist()
print("Categorical Features:", cat_features)

# Train-test split
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42
)

# CatBoost Pool
train_pool = Pool(X_train, y_train, cat_features=cat_features)
test_pool = Pool(X_test, y_test, cat_features=cat_features)

# Initialize CatBoostClassifier
model = CatBoostClassifier(
    iterations=500,
    learning_rate=0.1,
    depth=6,
    eval_metric='Accuracy',
    verbose=100
)

# Train the model
model.fit(train_pool, eval_set=test_pool, use_best_model=True)

# Evaluate
y_pred = model.predict(X_test)
print("\nClassification Report:\n", classification_report(y_test, y_pred))
print("\nConfusion Matrix:\n", confusion_matrix(y_test, y_pred))

# Save the model
model.save_model("refactoring_model.cbm")
print("\nRefactoring Need Model trained and saved! ✅")