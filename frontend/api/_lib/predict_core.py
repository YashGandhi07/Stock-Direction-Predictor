"""Shared prediction logic used by both the key-gated public API
(api/predict.py) and the browser-facing proxy (api/dashboard-predict.py).

Kept here (under _lib, which Vercel never routes) so neither caller pays for
a duplicate model-loading implementation.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, time
from zoneinfo import ZoneInfo

import joblib
import pandas as pd
import yfinance as yf

from _lib.ml_features import build_features
from _lib.explain import explain_prediction

MODELS_DIR = os.path.join(os.path.dirname(__file__), "models")
TICKERS = ["AMZN", "AAPL", "MSFT", "GOOGL", "NVDA", "TSLA", "META"]
HORIZONS = (1, 5, 30)

NEW_YORK = ZoneInfo("America/New_York")
CLOSE_SETTLED = time(16, 30)

_model_cache: dict[str, dict] = {}


def _load_artifact(ticker: str, horizon: int):
    key = f"{ticker}_h{horizon}"
    if key in _model_cache:
        return _model_cache[key]
    joblib_path = os.path.join(MODELS_DIR, f"{key}.joblib")
    meta_path = os.path.join(MODELS_DIR, f"{key}.meta.json")
    if not os.path.exists(joblib_path):
        return None
    artifact = joblib.load(joblib_path)
    meta = json.load(open(meta_path)) if os.path.exists(meta_path) else {}
    entry = {"model": artifact["model"], "feature_cols": artifact["feature_cols"], "meta": meta}
    _model_cache[key] = entry
    return entry


def fetch_prices(ticker: str, now: datetime) -> pd.DataFrame:
    """Same input as training and the forecast log: unadjusted closes of completed sessions."""
    hist = yf.download(ticker, period="1y", interval="1d", auto_adjust=False, progress=False)
    if hist is None or hist.empty:
        raise RuntimeError(f"no price data returned for {ticker}")
    if isinstance(hist.columns, pd.MultiIndex):
        hist.columns = hist.columns.get_level_values(0)
    prices = hist.rename(columns={"Close": "close", "Volume": "volume"})[["close", "volume"]]
    prices.index = pd.DatetimeIndex(prices.index).tz_localize(None).normalize()
    local = now.astimezone(NEW_YORK)
    today = pd.Timestamp(local.date())
    last_complete = today if local.time() >= CLOSE_SETTLED else today - pd.Timedelta(days=1)
    return prices.sort_index()[lambda p: p.index <= last_complete].dropna(subset=["close"])


def _predict_ticker(ticker: str) -> list[dict]:
    prices = fetch_prices(ticker, datetime.now(NEW_YORK))

    features = build_features(prices)
    last_row = features.dropna().iloc[-1:]
    if last_row.empty:
        return []

    results = []
    for h in HORIZONS:
        try:
            entry = _load_artifact(ticker, h)
            if entry is None:
                continue
            X = last_row.reindex(columns=entry["feature_cols"])
            if X.isnull().any(axis=None):
                continue
            model = entry["model"]
            model_name = entry["meta"].get("best_model", "unknown")
            pred = int(model.predict(X)[0])
            proba = model.predict_proba(X)[0]
            # The baseline is a rule, not a probability model: its 0/1 output is not a confidence.
            confidence = None if model_name == "naive" else round(float(proba[pred]), 4)
            explanation = explain_prediction(model_name, model, entry["feature_cols"], X)
            results.append(
                {
                    "ticker": ticker,
                    "horizon": h,
                    "direction": "up" if pred == 1 else "down",
                    "confidence": confidence,
                    "model": model_name,
                    "cvAccuracy": entry["meta"].get("cv_results", {}).get(model_name, {}).get("mean_accuracy"),
                    "explanation": explanation,
                }
            )
        except Exception as e:  # noqa: BLE001
            print(f"predict failed for {ticker} h={h}: {e}")
    return results


def run_predictions() -> dict:
    predictions = []
    for ticker in TICKERS:
        try:
            predictions.extend(_predict_ticker(ticker))
        except Exception as e:  # noqa: BLE001
            print(f"predict failed for {ticker}: {e}")
    return {"predictions": predictions, "generatedAt": pd.Timestamp.utcnow().isoformat()}
