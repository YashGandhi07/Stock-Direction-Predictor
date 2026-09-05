"""Per-prediction feature attribution -- SHAP-equivalent math computed directly,
not the `shap` package (whose numba/llvmlite dependencies alone are ~150MB,
which would risk repeating the xgboost bundle-size deploy failure).

For a linear model, exact Shapley values under a mean-feature baseline reduce
to a closed form: contribution_i = coef_i * (x_i_scaled - 0), since the
baseline (scaled feature = 0, i.e. the training mean) contributes nothing by
construction and the model is additive in the scaled features. This is not an
approximation -- it's the same value shap.LinearExplainer would return for a
linear model with an independent-feature, mean-value baseline.

For the naive baseline, the explanation is exact by construction (it looks at
exactly one feature). For random forest, per-instance Shapley values require
the Tree SHAP algorithm, which is nontrivial to hand-implement correctly; we
report the model's built-in (global, impurity-based) feature importances
instead and label them honestly as global, not per-prediction.
"""
from __future__ import annotations

FEATURE_LABELS = {
    "sma_5": "5-day moving average",
    "sma_10": "10-day moving average",
    "sma_20": "20-day moving average",
    "sma_50": "50-day moving average",
    "close_over_sma_20": "price vs 20-day average",
    "close_over_sma_50": "price vs 50-day average",
    "rsi_14": "14-day RSI",
    "macd": "MACD",
    "macd_signal": "MACD signal line",
    "macd_hist": "MACD histogram",
    "bb_mid": "Bollinger midline",
    "bb_upper": "Bollinger upper band",
    "bb_lower": "Bollinger lower band",
    "bb_pct_b": "Bollinger Band position",
    "bb_bandwidth": "Bollinger bandwidth",
    "ret_lag_1": "yesterday's return",
    "ret_lag_2": "2-day-ago return",
    "ret_lag_3": "3-day-ago return",
    "ret_lag_5": "5-day-ago return",
    "ret_lag_10": "10-day-ago return",
    "volatility_5": "5-day volatility",
    "volatility_10": "10-day volatility",
    "volatility_20": "20-day volatility",
    "volume_ratio_5": "5-day volume ratio",
    "volume_ratio_20": "20-day volume ratio",
}


def explain_prediction(model_name: str, model, feature_cols: list[str], x_row) -> dict:
    """Return {kind, top: [{feature, label, contribution, direction}]} for one prediction."""
    if model_name == "naive":
        val = float(x_row["ret_lag_1"].iloc[0])
        return {
            "kind": "exact",
            "note": "Naive baseline looks at exactly one signal.",
            "top": [
                {
                    "feature": "ret_lag_1",
                    "label": FEATURE_LABELS["ret_lag_1"],
                    "contribution": val,
                    "direction": "up" if val > 0 else "down",
                }
            ],
        }

    if model_name == "logistic_regression":
        scaler = model.named_steps["scaler"]
        clf = model.named_steps["clf"]
        scaled = scaler.transform(x_row[feature_cols])[0]
        contributions = clf.coef_[0] * scaled
        order = sorted(range(len(feature_cols)), key=lambda i: -abs(contributions[i]))[:4]
        return {
            "kind": "linear_exact",
            "note": "Exact per-prediction attribution (closed-form linear decomposition).",
            "top": [
                {
                    "feature": feature_cols[i],
                    "label": FEATURE_LABELS.get(feature_cols[i], feature_cols[i]),
                    "contribution": float(contributions[i]),
                    "direction": "up" if contributions[i] > 0 else "down",
                }
                for i in order
            ],
        }

    if model_name == "random_forest":
        importances = model.feature_importances_
        order = sorted(range(len(feature_cols)), key=lambda i: -importances[i])[:4]
        return {
            "kind": "global_importance",
            "note": "Global feature importance (impurity-based) -- not specific to this one prediction.",
            "top": [
                {
                    "feature": feature_cols[i],
                    "label": FEATURE_LABELS.get(feature_cols[i], feature_cols[i]),
                    "contribution": float(importances[i]),
                    "direction": None,
                }
                for i in order
            ],
        }

    return {"kind": "unavailable", "note": f"No explanation available for model type '{model_name}'.", "top": []}
