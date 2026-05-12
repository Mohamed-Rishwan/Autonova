from pathlib import Path

import joblib
import pandas as pd
from catboost import CatBoostClassifier, Pool

from quality_score_model.extract_features import extract_file_features

BASE_DIR = Path(__file__).resolve().parent
COMBINED_COLUMNS = ["Model", "Item_ID", "Prediction", "Probability"]
RISK_MAP = {0: "Low", 1: "Medium", 2: "High"}


def _ensure_columns(df: pd.DataFrame, needed_cols, label: str):
    missing = [col for col in needed_cols if col not in df.columns]
    if missing:
        raise ValueError(f"{label} is missing required columns: {missing}")


def _empty_combined() -> pd.DataFrame:
    return pd.DataFrame(columns=COMBINED_COLUMNS)


def run_bug_prediction() -> pd.DataFrame:
    model_path = BASE_DIR / "bug_prediction_model" / "autonova_bug_model.pkl"
    input_path = BASE_DIR / "bug_prediction_model" / "data.xlsx"
    output_path = BASE_DIR / "bug_prediction_model" / "bug_prediction_results.csv"

    model = joblib.load(model_path)
    data = pd.read_excel(input_path)

    feature_cols = list(getattr(model, "feature_names_in_", []))
    if not feature_cols:
        excluded = {"defect", "bug_fix_commits", "past_defects", "build_failures"}
        feature_cols = [col for col in data.columns if col not in excluded]

    _ensure_columns(data, feature_cols, "Bug input data")
    x_input = data[feature_cols]

    preds = model.predict(x_input)
    bug_probs = [None] * len(preds)

    if hasattr(model, "predict_proba"):
        proba = model.predict_proba(x_input)
        class_to_idx = {cls: idx for idx, cls in enumerate(model.classes_)}
        defect_idx = class_to_idx.get(1, 0)
        bug_probs = proba[:, defect_idx]

    results = pd.DataFrame(
        {
            "Record_ID": range(1, len(preds) + 1),
            "Bug_Predicted": preds,
            "Probability_Bug": bug_probs,
        }
    )
    results.to_csv(output_path, index=False)

    if results.empty:
        return _empty_combined()

    combined = pd.DataFrame(
        {
            "Model": "Bug_Prediction",
            "Item_ID": [f"row_{i}" for i in results["Record_ID"]],
            "Prediction": results["Bug_Predicted"],
            "Probability": results["Probability_Bug"],
        }
    )
    return combined


def run_nasa_prediction() -> pd.DataFrame:
    model_path = BASE_DIR / "nasa_defect_model" / "nasa_defect_model.cbm"
    input_path = BASE_DIR / "nasa_defect_model" / "nasa_test.csv"
    output_path = BASE_DIR / "nasa_defect_model" / "nasa_defect_predictions.csv"

    model = CatBoostClassifier()
    model.load_model(str(model_path))

    data = pd.read_csv(input_path)
    feature_cols = model.feature_names_
    _ensure_columns(data, feature_cols, "NASA input data")
    x_input = data[feature_cols]

    cat_features = x_input.select_dtypes(include=["object", "string"]).columns.tolist()
    pool = Pool(x_input, cat_features=cat_features)

    preds = model.predict(pool).reshape(-1)
    defect_probs = [None] * len(preds)

    if hasattr(model, "predict_proba"):
        proba = model.predict_proba(pool)
        class_to_idx = {cls: idx for idx, cls in enumerate(model.classes_)}
        defect_idx = class_to_idx.get(1, 0)
        defect_probs = proba[:, defect_idx]

    out = data.copy()
    out["Defect_Predicted"] = preds
    out["Probability_Defect"] = defect_probs
    out.to_csv(output_path, index=False)

    if out.empty:
        return _empty_combined()

    if "Index" in out.columns:
        item_ids = [f"Index_{i}" for i in out["Index"]]
    else:
        item_ids = [f"row_{i + 1}" for i in range(len(out))]

    combined = pd.DataFrame(
        {
            "Model": "NASA_Defect",
            "Item_ID": item_ids,
            "Prediction": out["Defect_Predicted"],
            "Probability": out["Probability_Defect"],
        }
    )
    return combined


def run_quality_prediction() -> pd.DataFrame:
    model_path = BASE_DIR / "quality_score_model" / "quality_score_model.pkl"
    sample_dir = BASE_DIR / "quality_score_model" / "sample_code_files"
    output_path = BASE_DIR / "quality_score_model" / "quality_score_predictions.csv"

    model = joblib.load(model_path)
    rows = []

    for file_path in sorted(sample_dir.glob("*.py")):
        features = extract_file_features(str(file_path))
        x_input = [
            [
                features["lines_of_code"],
                features["cyclomatic_complexity"],
                features["num_functions"],
                features["num_classes"],
                features["max_depth"],
                features["comment_ratio"],
            ]
        ]
        pred = int(model.predict(x_input)[0])

        prob_map = {0: None, 1: None, 2: None}
        if hasattr(model, "predict_proba"):
            probs = model.predict_proba(x_input)[0]
            for idx, cls in enumerate(model.classes_):
                prob_map[int(cls)] = probs[idx]

        rows.append(
            {
                "File_Name": file_path.name,
                "Predicted_Quality_Score": pred,
                "Probability_Class_0": prob_map[0],
                "Probability_Class_1": prob_map[1],
                "Probability_Class_2": prob_map[2],
            }
        )

    results = pd.DataFrame(rows)
    if results.empty:
        results = pd.DataFrame(
            columns=[
                "File_Name",
                "Predicted_Quality_Score",
                "Probability_Class_0",
                "Probability_Class_1",
                "Probability_Class_2",
            ]
        )

    results.to_csv(output_path, index=False)

    if results.empty:
        return _empty_combined()

    probabilities = []
    for _, row in results.iterrows():
        class_col = f"Probability_Class_{int(row['Predicted_Quality_Score'])}"
        probabilities.append(row.get(class_col))

    combined = pd.DataFrame(
        {
            "Model": "Quality_Score",
            "Item_ID": results["File_Name"],
            "Prediction": results["Predicted_Quality_Score"],
            "Probability": probabilities,
        }
    )
    return combined


def run_test_failure_prediction() -> pd.DataFrame:
    model_path = BASE_DIR / "test_failure_model" / "test_failure_model.pkl"
    sample_dir = BASE_DIR / "test_failure_model" / "sample_code_files"
    output_path = BASE_DIR / "test_failure_model" / "test_failure_predictions.csv"

    model = joblib.load(model_path)
    rows = []

    for file_path in sorted(sample_dir.glob("*.py")):
        features = extract_file_features(str(file_path))
        x_input = [
            [
                features["lines_of_code"],
                features["cyclomatic_complexity"],
                features["num_functions"],
                features["num_classes"],
                features["max_depth"],
                features["comment_ratio"],
                features["code_quality"],
            ]
        ]

        pred = int(model.predict(x_input)[0])

        prob_map = {0: None, 1: None, 2: None}
        if hasattr(model, "predict_proba"):
            probs = model.predict_proba(x_input)[0]
            for idx, cls in enumerate(model.classes_):
                prob_map[int(cls)] = probs[idx]

        rows.append(
            {
                "File_Name": file_path.name,
                "Predicted_Risk_Class": pred,
                "Predicted_Risk_Label": RISK_MAP.get(pred, str(pred)),
                "Probability_Class_0": prob_map[0],
                "Probability_Class_1": prob_map[1],
                "Probability_Class_2": prob_map[2],
            }
        )

    results = pd.DataFrame(rows)
    if results.empty:
        results = pd.DataFrame(
            columns=[
                "File_Name",
                "Predicted_Risk_Class",
                "Predicted_Risk_Label",
                "Probability_Class_0",
                "Probability_Class_1",
                "Probability_Class_2",
            ]
        )

    results.to_csv(output_path, index=False)

    if results.empty:
        return _empty_combined()

    probabilities = []
    for _, row in results.iterrows():
        class_col = f"Probability_Class_{int(row['Predicted_Risk_Class'])}"
        probabilities.append(row.get(class_col))

    combined = pd.DataFrame(
        {
            "Model": "Test_Failure",
            "Item_ID": results["File_Name"],
            "Prediction": results["Predicted_Risk_Label"],
            "Probability": probabilities,
        }
    )
    return combined


def run_refactoring_prediction() -> pd.DataFrame:
    model_path = BASE_DIR / "refactoring_model" / "refactoring_model.cbm"
    input_path = BASE_DIR / "refactoring_model" / "refactoring_data.csv"
    output_path = BASE_DIR / "refactoring_model" / "refactoring_predictions.csv"

    model = CatBoostClassifier()
    model.load_model(str(model_path))

    data = pd.read_csv(input_path)
    processed = data.copy()

    processed["review_date"] = pd.to_datetime(
        processed["review_date"], errors="coerce", dayfirst=True
    )
    processed["review_date_numeric"] = (
        processed["review_date"] - pd.Timestamp("1970-01-01")
    ).dt.days
    processed["review_date_numeric"] = processed["review_date_numeric"].fillna(0)

    for col in ["review_date", "refactoring_applied", "project_id"]:
        if col in processed.columns:
            processed = processed.drop(columns=[col])

    feature_cols = model.feature_names_
    _ensure_columns(processed, feature_cols, "Refactoring input data")
    x_input = processed[feature_cols].copy()

    num_cols = x_input.select_dtypes(include="number").columns
    x_input[num_cols] = x_input[num_cols].fillna(0)

    cat_cols = x_input.select_dtypes(include=["object", "string"]).columns.tolist()
    x_input[cat_cols] = x_input[cat_cols].fillna("Unknown")

    pool = Pool(x_input, cat_features=cat_cols)
    preds = model.predict(pool).reshape(-1)

    yes_probs = [None] * len(preds)
    if hasattr(model, "predict_proba"):
        proba = model.predict_proba(pool)
        class_to_idx = {cls: idx for idx, cls in enumerate(model.classes_)}
        yes_idx = class_to_idx.get("Yes", 0)
        yes_probs = proba[:, yes_idx]

    out = data.copy()
    out["Refactoring_Predicted"] = preds
    out["Probability_Yes"] = yes_probs
    out.to_csv(output_path, index=False)

    if out.empty:
        return _empty_combined()

    if "module_name" in out.columns:
        item_ids = out["module_name"].astype(str)
    else:
        item_ids = [f"row_{i + 1}" for i in range(len(out))]

    combined = pd.DataFrame(
        {
            "Model": "Refactoring",
            "Item_ID": item_ids,
            "Prediction": out["Refactoring_Predicted"],
            "Probability": out["Probability_Yes"],
        }
    )
    return combined


def main():
    steps = [
        ("Bug Prediction", run_bug_prediction),
        ("NASA Defect Prediction", run_nasa_prediction),
        ("Quality Score Prediction", run_quality_prediction),
        ("Test Failure Prediction", run_test_failure_prediction),
        ("Refactoring Prediction", run_refactoring_prediction),
    ]

    all_combined_rows = []
    summary_rows = []

    for step_name, step_func in steps:
        try:
            combined = step_func()
            all_combined_rows.append(combined)
            summary_rows.append(
                {
                    "Model": step_name,
                    "Status": "Success",
                    "Rows": len(combined),
                    "Error": "",
                }
            )
            print(f"[OK] {step_name} completed. Rows: {len(combined)}")
        except Exception as exc:
            summary_rows.append(
                {
                    "Model": step_name,
                    "Status": "Failed",
                    "Rows": 0,
                    "Error": str(exc),
                }
            )
            print(f"[ERROR] {step_name} failed: {exc}")

    if all_combined_rows:
        combined_df = pd.concat(all_combined_rows, ignore_index=True)
        combined_path = BASE_DIR / "combined_pipeline_predictions.csv"
        combined_df.to_csv(combined_path, index=False)
        print(f"[OK] Combined predictions saved: {combined_path}")

    summary_df = pd.DataFrame(summary_rows)
    summary_path = BASE_DIR / "combined_pipeline_summary.csv"
    summary_df.to_csv(summary_path, index=False)
    print(f"[OK] Pipeline summary saved: {summary_path}")


if __name__ == "__main__":
    main()
