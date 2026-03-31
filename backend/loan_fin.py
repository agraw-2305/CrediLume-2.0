import argparse
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import classification_report, roc_auc_score
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder


def build_pipeline(X_train: pd.DataFrame) -> Pipeline:
    numeric_features = X_train.select_dtypes(include=["int64", "float64", "int32", "float32"]).columns.tolist()
    categorical_features = X_train.select_dtypes(include=["object", "category", "bool"]).columns.tolist()

    numeric_transformer = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
        ]
    )

    categorical_transformer = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("onehot", OneHotEncoder(handle_unknown="ignore")),
        ]
    )

    preprocessor = ColumnTransformer(
        transformers=[
            ("num", numeric_transformer, numeric_features),
            ("cat", categorical_transformer, categorical_features),
        ]
    )

    rf_pipeline = Pipeline(
        steps=[
            ("preprocessor", preprocessor),
            (
                "model",
                RandomForestClassifier(
                    n_estimators=300,
                    max_depth=12,
                    min_samples_split=10,
                    min_samples_leaf=5,
                    max_features="sqrt",
                    class_weight="balanced",
                    random_state=42,
                    n_jobs=-1,
                ),
            ),
        ]
    )

    return rf_pipeline


def train_model(csv_path: Path, model_path: Path) -> None:
    df = pd.read_csv(csv_path)

    if "Gender" in df.columns:
        df["Gender"] = df["Gender"].replace("Sex Not Available", np.nan)

    if "age" in df.columns:
        age_mapping = {
            "<25": 20,
            "25-34": 30,
            "35-44": 40,
            "45-54": 50,
            "55-64": 60,
            "65-74": 70,
            ">74": 80,
        }
        df["age"] = df["age"].replace(age_mapping)

    drop_cols = [
        col
        for col in ["ID", "year", "Interest_rate_spread", "rate_of_interest", "Upfront_charges", "property_value", "LTV"]
        if col in df.columns
    ]
    if drop_cols:
        df = df.drop(columns=drop_cols)

    target_col = "Status"
    if target_col not in df.columns:
        raise ValueError("Status column not found in dataset")

    X = df.drop(columns=[target_col])
    y = df[target_col]

    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y,
        test_size=0.20,
        random_state=42,
        stratify=y,
    )

    pipeline = build_pipeline(X_train)

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    cv_f1 = cross_val_score(pipeline, X_train, y_train, cv=cv, scoring="f1", n_jobs=-1)
    cv_auc = cross_val_score(pipeline, X_train, y_train, cv=cv, scoring="roc_auc", n_jobs=-1)

    print(f"CV F1: {cv_f1.mean():.4f} +/- {cv_f1.std():.4f}")
    print(f"CV ROC-AUC: {cv_auc.mean():.4f} +/- {cv_auc.std():.4f}")

    pipeline.fit(X_train, y_train)

    y_pred = pipeline.predict(X_test)
    print("\nClassification report:\n")
    print(classification_report(y_test, y_pred))

    if hasattr(pipeline, "predict_proba"):
        y_prob = pipeline.predict_proba(X_test)[:, 1]
        print(f"Test ROC-AUC: {roc_auc_score(y_test, y_prob):.4f}")

    joblib.dump(pipeline, model_path)
    print(f"\nSaved model to: {model_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Train and save loan default model pipeline")
    parser.add_argument("--data", default="Loan_Default.csv", help="Path to training CSV")
    parser.add_argument("--out", default="loan_default_model.pkl", help="Output model path")
    args = parser.parse_args()

    train_model(Path(args.data), Path(args.out))


if __name__ == "__main__":
    main()
