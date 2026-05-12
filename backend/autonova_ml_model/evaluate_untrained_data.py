import pandas as pd
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
import joblib
from pathlib import Path
from catboost import CatBoostClassifier, Pool

try:
    from quality_score_model.extract_features import extract_file_features
except ImportError:
    pass

BASE_DIR = Path(__file__).resolve().parent

def print_metrics(y_true, y_pred, model_name):
    acc = accuracy_score(y_true, y_pred)
    print(f">> {model_name.upper()} ACCURACY ON UNSEEN DATA: {acc*100:.2f}%\n")
    print("--- Detailed Classification Report ---")
    try:
        print(classification_report(y_true, y_pred))
    except Exception:
        print("Cannot print classification report accurately.")
    print("--- Confusion Matrix ---")
    print(confusion_matrix(y_true, y_pred))
    print("============================================================\n")

def evaluate_bug_prediction(untrained_data_path: str):
    print(f"\n{'='*60}")
    print(f"--- 1. Evaluating Bug Prediction (Random Forest) ---")
    data = pd.read_excel(untrained_data_path) if untrained_data_path.endswith('.xlsx') else pd.read_csv(untrained_data_path)
    model = joblib.load(BASE_DIR / "bug_prediction_model" / "autonova_bug_model.pkl")
    
    if 'defect' not in data.columns:
        print("ERROR: Missing 'defect' target column.")
        return
        
    y_true = data['defect']
    feature_cols = list(getattr(model, "feature_names_in_", []))
    if not feature_cols:
         excluded = {"defect", "bug_fix_commits", "past_defects", "build_failures"}
         feature_cols = [col for col in data.columns if col not in excluded]

    X_test = data[feature_cols]
    y_pred = model.predict(X_test)
    print_metrics(y_true, y_pred, "Bug Prediction")

def evaluate_nasa_prediction(untrained_data_path: str):
    print(f"\n{'='*60}")
    print(f"--- 2. Evaluating NASA Defect Prediction (CatBoost) ---")
    data = pd.read_csv(untrained_data_path)
    model = CatBoostClassifier()
    model.load_model(str(BASE_DIR / "nasa_defect_model" / "nasa_defect_model.cbm"))
    
    target_col = 'Defective'
    if target_col not in data.columns:
        if 'defects' in data.columns: target_col = 'defects'
        elif 'defect' in data.columns: target_col = 'defect'
        else:
            print(f"ERROR: Missing target column (e.g., 'Defective') in {untrained_data_path}.")
            return
            
    y_true = data[target_col].astype(int)
    feature_cols = model.feature_names_
    X_test = data[feature_cols].copy()
    
    cat_features = X_test.select_dtypes(include=["object", "string"]).columns.tolist()
    pool = Pool(X_test, cat_features=cat_features)
    
    y_pred_probs = model.predict(pool)
    y_pred = [int(p) if str(p).isdigit() else p for p in y_pred_probs.reshape(-1)]
    
    print_metrics(y_true, y_pred, "NASA Defect Prediction")

def evaluate_refactoring_model(untrained_data_path: str):
    print(f"\n{'='*60}")
    print(f"--- 3. Evaluating Refactoring Prediction (CatBoost) ---")
    data = pd.read_csv(untrained_data_path)
    model = CatBoostClassifier()
    model.load_model(str(BASE_DIR / "refactoring_model" / "refactoring_model.cbm"))
    
    if 'refactoring_applied' not in data.columns:
        print("ERROR: Missing 'refactoring_applied' target column.")
        return
        
    y_true = data['refactoring_applied']
    
    processed = data.copy()
    processed["review_date"] = pd.to_datetime(processed["review_date"], errors="coerce", dayfirst=True)
    processed["review_date_numeric"] = (processed["review_date"] - pd.Timestamp("1970-01-01")).dt.days
    processed["review_date_numeric"] = processed["review_date_numeric"].fillna(0)
    for col in ["review_date", "refactoring_applied", "project_id"]:
        if col in processed.columns:
             processed = processed.drop(columns=[col])
             
    feature_cols = model.feature_names_
    X_test = processed[feature_cols].copy()
    num_cols = X_test.select_dtypes(include="number").columns
    X_test[num_cols] = X_test[num_cols].fillna(0)
    cat_cols = X_test.select_dtypes(include=["object", "string"]).columns.tolist()
    X_test[cat_cols] = X_test[cat_cols].fillna("Unknown")
    
    pool = Pool(X_test, cat_features=cat_cols)
    y_pred = model.predict(pool).reshape(-1)
    
    print_metrics(y_true, y_pred, "Refactoring Prediction")
    
def evaluate_quality_score(csv_labels_path: str, code_dir_path: str):
    print(f"\n{'='*60}")
    print(f"--- 4. Evaluating Quality Score (Random Forest) ---")
    try:
        labels_df = pd.read_csv(csv_labels_path)
        y_true_dict = dict(zip(labels_df['File_Name'], labels_df['true_quality_score']))
    except FileNotFoundError:
        print(f"ERROR: Missing labels CSV mapping file: {csv_labels_path}")
        return

    model = joblib.load(BASE_DIR / "quality_score_model" / "quality_score_model.pkl")
    sample_dir = Path(code_dir_path)
    y_true_list, y_pred_list = [], []
    
    for file_path in sorted(sample_dir.glob("*.py")):
        if file_path.name not in y_true_dict: continue
        true_val = int(y_true_dict[file_path.name])
        features = extract_file_features(str(file_path))
        x_input = [[features["lines_of_code"], features["cyclomatic_complexity"], features["num_functions"], features["num_classes"], features["max_depth"], features["comment_ratio"]]]
        pred = int(model.predict(x_input)[0])
        y_true_list.append(true_val)
        y_pred_list.append(pred)
        
    if len(y_true_list) > 0: print_metrics(y_true_list, y_pred_list, "Quality Score Prediction")

def evaluate_test_failure(csv_labels_path: str, code_dir_path: str):
    print(f"\n{'='*60}")
    print(f"--- 5. Evaluating Test Failure (Random Forest) ---")
    try:
        labels_df = pd.read_csv(csv_labels_path)
        y_true_dict = dict(zip(labels_df['File_Name'], labels_df['true_risk_class']))
    except FileNotFoundError:
        print(f"ERROR: Missing labels CSV mapping file: {csv_labels_path}")
        return

    model = joblib.load(BASE_DIR / "test_failure_model" / "test_failure_model.pkl")
    sample_dir = Path(code_dir_path)
    y_true_list, y_pred_list = [], []
    
    for file_path in sorted(sample_dir.glob("*.py")):
        if file_path.name not in y_true_dict: continue
        true_val = int(y_true_dict[file_path.name])
        features = extract_file_features(str(file_path))
        x_input = [[features["lines_of_code"], features["cyclomatic_complexity"], features["num_functions"], features["num_classes"], features["max_depth"], features["comment_ratio"], features.get("code_quality", 0)]]
        pred = int(model.predict(x_input)[0])
        y_true_list.append(true_val)
        y_pred_list.append(pred)

    if len(y_true_list) > 0: print_metrics(y_true_list, y_pred_list, "Test Failure Prediction")

if __name__ == "__main__":
    print("\n[STARTING FULL AUTONOVA 5-MODEL EVALUATION ON UNTRAINED DATA]")
    
    untrained_bug_data         = str(BASE_DIR / "bug_prediction_model" / "data.xlsx")
    untrained_nasa_data        = str(BASE_DIR / "nasa_defect_model" / "nasa_test.csv")
    untrained_refact_data      = str(BASE_DIR / "refactoring_model" / "refactoring_data.csv")
    
    untrained_qual_labels      = str(BASE_DIR / "quality_score_model" / "unseen_labels.csv")
    untrained_qual_code_dir    = str(BASE_DIR / "quality_score_model" / "sample_code_files")
    
    untrained_test_labels      = str(BASE_DIR / "test_failure_model" / "unseen_labels.csv")
    untrained_test_code_dir    = str(BASE_DIR / "test_failure_model" / "sample_code_files")

    evaluate_bug_prediction(untrained_bug_data)
    evaluate_nasa_prediction(untrained_nasa_data)
    evaluate_refactoring_model(untrained_refact_data)
    evaluate_quality_score(untrained_qual_labels, untrained_qual_code_dir)
    evaluate_test_failure(untrained_test_labels, untrained_test_code_dir)
