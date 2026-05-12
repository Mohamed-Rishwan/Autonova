# train_nasa_model.py

import pandas as pd
from catboost import CatBoostClassifier, Pool
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, confusion_matrix

# Load the training dataset
data = pd.read_csv("nasa_train.csv")  # put your train sample or full CSV here

# Check columns
print("Columns:", data.columns)

# Split features and target
X = data.drop("Defect", axis=1)
y = data["Defect"]

# Identify categorical features if any (for this NASA dataset, usually numeric)
cat_features = X.select_dtypes(include='object').columns.tolist()
print("Categorical Features:", cat_features)

# Split into train and validation sets
X_train, X_val, y_train, y_val = train_test_split(
    X, y, test_size=0.2, random_state=42
)

# Create CatBoost Pool objects
train_pool = Pool(X_train, y_train, cat_features=cat_features)
val_pool = Pool(X_val, y_val, cat_features=cat_features)

# Initialize CatBoost Classifier
model = CatBoostClassifier(
    iterations=500,
    learning_rate=0.1,
    depth=6,
    eval_metric='Accuracy',
    random_seed=42,
    verbose=100
)

# Train the model
model.fit(train_pool, eval_set=val_pool, use_best_model=True)

# Evaluate
y_pred = model.predict(X_val)
print("Classification Report:\n", classification_report(y_val, y_pred))
print("Confusion Matrix:\n", confusion_matrix(y_val, y_pred))

# Save the trained model
model.save_model("nasa_defect_model.cbm")
print("NASA Defect Model trained and saved! ✅")