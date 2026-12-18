"""Episode-held-out classical baselines on the same MarketLab dataset."""
import argparse
import json
import os

import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score, confusion_matrix
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from marketlab_data_engine import FEATURE_COLUMNS, HORIZONS
from train_marketlab_transformer import split_episodes


def run_baselines(data_path, output_dir="marketlab_models", seed=42):
    frame = pd.read_csv(data_path)
    train, _, test = split_episodes(frame, seed)
    os.makedirs(output_dir, exist_ok=True)
    results = []
    for horizon in HORIZONS:
        target = f"direction_{horizon}"
        tr = train.dropna(subset=[target])
        te = test.dropna(subset=[target]).copy()

        # Match the Transformer's sequence alignment:
        # only evaluate rows with at least 32 observations in the episode.
        te = te[te.groupby("episode_id").cumcount() >= 31]
        X_train = tr[FEATURE_COLUMNS].astype(float)
        y_train = tr[target].astype(int)
        X_test = te[FEATURE_COLUMNS].astype(float)
        y_test = te[target].astype(int)
        if y_train.nunique() < 2:
            raise ValueError(f"Training labels for horizon {horizon} have fewer than two classes.")
        models = {
            "Majority": DummyClassifier(strategy="most_frequent"),
            "Logistic Regression": Pipeline([
                ("imputer", SimpleImputer(strategy="median")),
                ("scaler", StandardScaler()),
                ("model", LogisticRegression(max_iter=2000, class_weight="balanced",
                                             random_state=seed))
            ]),
            "Random Forest": Pipeline([
                ("imputer", SimpleImputer(strategy="median")),
                ("model", RandomForestClassifier(
                    n_estimators=300, max_depth=8, min_samples_leaf=8,
                    class_weight="balanced_subsample", random_state=seed,
                    n_jobs=1
                ))
            ])
        }
        for name, model in models.items():
            model.fit(X_train, y_train)
            pred = model.predict(X_test)
            results.append({
                "horizon": horizon, "model": name,
                "accuracy": accuracy_score(y_test, pred),
                "balanced_accuracy": balanced_accuracy_score(y_test, pred),
                "macro_f1": f1_score(y_test, pred, average="macro", zero_division=0),
                "confusion_matrix": json.dumps(confusion_matrix(y_test, pred, labels=[0,1,2]).tolist()),
                "train_episodes": int(tr.episode_id.nunique()),
                "test_episodes": int(te.episode_id.nunique()),
            })
    out = pd.DataFrame(results)
    out.to_csv(os.path.join(output_dir, "classical_baselines.csv"), index=False)
    print(out.to_string(index=False))
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default="marketlab_data/marketlab_market_states.csv")
    parser.add_argument("--output-dir", default="marketlab_models")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    run_baselines(args.data, args.output_dir, args.seed)
