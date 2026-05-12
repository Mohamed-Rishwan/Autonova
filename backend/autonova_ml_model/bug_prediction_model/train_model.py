import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestClassifier
import joblib

# Load dataset
data = pd.read_excel("data.xlsx")

# Target column
target_column = "defect"

# Separate input and output
X = data.drop(["defect", "bug_fix_commits", "past_defects", "build_failures"], axis=1)
y = data["defect"]

# Split dataset
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42
)

# Create model
model = RandomForestClassifier()

# Train model
model.fit(X_train, y_train)

# Check accuracy
accuracy = model.score(X_test, y_test)
print("Accuracy:", accuracy)

# Save model
joblib.dump(model, "autonova_bug_model.pkl")

print("Model saved successfully!")