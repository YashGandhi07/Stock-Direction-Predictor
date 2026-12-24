"""End-to-end training pipeline: data -> features -> walk-forward CV -> model artifact.

This is the ONLY place a model gets trained. The API never trains on request --
it just loads whatever artifact this script last produced (see frontend/api/_lib/predict_core.py).

Usage:
    python -m backend.ml.training.train --ticker AAPL --horizon 1
    python -m backend.ml.training.train --ticker AAPL --horizon 1 5 30 --models naive logistic_regression random_forest xgboost
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import pandas as pd

from backend.ml.data.loader import load_prices
from backend.ml.features.build import build_dataset, DEFAULT_HORIZONS
from backend.ml.models.registry import make_model, MODEL_NAMES
from backend.ml.training.splits import walk_forward_splits
from backend.ml.evaluation.metrics import evaluate_predictions

MODELS_DIR = Path(__file__).resolve().parents[3] / "models"


def cross_validate(dataset: pd.DataFrame, feature_cols: list[str], target_col: str, model_name: str, n_splits: int = 5, gap: int = 0):
    X = dataset[feature_cols]
    y = dataset[target_col].astype(int)
    folds = walk_forward_splits(len(dataset), n_splits=n_splits, gap=gap)

    fold_metrics = []
    for i, fold in enumerate(folds):
        X_train, y_train = X.iloc[fold.train_idx], y.iloc[fold.train_idx]
        X_test, y_test = X.iloc[fold.test_idx], y.iloc[fold.test_idx]

        model = make_model(model_name)
        model.fit(X_train, y_train)
        y_pred = model.predict(X_test)
        y_proba = model.predict_proba(X_test) if hasattr(model, "predict_proba") else None

        fold_metrics.append(evaluate_predictions(y_test.to_numpy(), y_pred, y_proba, fold=i, train_size=len(X_train)))

    return fold_metrics


def summarize(fold_metrics) -> dict:
    import numpy as np

    accs = [f.accuracy for f in fold_metrics]
    f1s = [f.f1 for f in fold_metrics]
    aucs = [f.roc_auc for f in fold_metrics if f.roc_auc is not None]
    return {
        "mean_accuracy": float(np.mean(accs)),
        "std_accuracy": float(np.std(accs)),
        "mean_f1": float(np.mean(f1s)),
        "mean_roc_auc": float(np.mean(aucs)) if aucs else None,
        "folds": [f.to_dict() for f in fold_metrics],
    }


def train_and_save(ticker: str, horizon: int, model_names: list[str], n_splits: int = 5) -> dict:
    prices = load_prices(ticker)
    dataset = build_dataset(prices, horizons=(horizon,))
    target_col = f"target_{horizon}d"
    feature_cols = [c for c in dataset.columns if not c.startswith("target_")]

    results = {}
    for name in model_names:
        gap = horizon  # avoid boundary leakage: label(t) needs close(t+horizon)
        fold_metrics = cross_validate(dataset, feature_cols, target_col, name, n_splits=n_splits, gap=gap)
        results[name] = summarize(fold_metrics)

    best_name = max(results, key=lambda n: results[n]["mean_accuracy"])

    # Refit the best model on ALL available data for serving.
    final_model = make_model(best_name)
    X_all, y_all = dataset[feature_cols], dataset[target_col].astype(int)
    final_model.fit(X_all, y_all)

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    artifact_path = MODELS_DIR / f"{ticker.upper()}_h{horizon}.joblib"
    joblib.dump({"model": final_model, "feature_cols": feature_cols, "model_name": best_name}, artifact_path)

    metadata = {
        "ticker": ticker.upper(),
        "horizon_days": horizon,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "data_range": [str(prices.index.min().date()), str(prices.index.max().date())],
        "n_rows": len(dataset),
        "feature_cols": feature_cols,
        "best_model": best_name,
        "cv_results": results,
    }
    meta_path = MODELS_DIR / f"{ticker.upper()}_h{horizon}.meta.json"
    meta_path.write_text(json.dumps(metadata, indent=2))

    return metadata


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ticker", default="AAPL")
    parser.add_argument("--horizon", type=int, nargs="+", default=list(DEFAULT_HORIZONS))
    parser.add_argument("--models", nargs="+", default=list(MODEL_NAMES))
    parser.add_argument("--n-splits", type=int, default=5)
    args = parser.parse_args()

    for h in args.horizon:
        print(f"\n=== Training {args.ticker} horizon={h}d ===")
        metadata = train_and_save(args.ticker, h, args.models, n_splits=args.n_splits)
        print(f"Best model: {metadata['best_model']}")
        for name, res in metadata["cv_results"].items():
            print(f"  {name:20s} acc={res['mean_accuracy']:.4f} f1={res['mean_f1']:.4f} auc={res['mean_roc_auc']}")


if __name__ == "__main__":
    main()
