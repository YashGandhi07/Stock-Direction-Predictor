"""Pickle-compatibility shim.

train.py (backend/ml/models/registry.py) pickles NaiveBaseline instances via
joblib, and pickle records the class's defining module path
(backend.ml.models.registry) inside the file. To unpickle those artifacts
here, this module must exist at that exact import path and define a
class-compatible NaiveBaseline -- this is that shim, not a re-implementation
for its own sake. Keep in sync with backend/ml/models/registry.py's
NaiveBaseline by hand.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, ClassifierMixin


class NaiveBaseline(BaseEstimator, ClassifierMixin):
    def fit(self, X: pd.DataFrame, y: pd.Series):
        self.classes_ = np.array([0, 1])
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        return (X["ret_lag_1"] > 0).astype(int).to_numpy()

    def predict_proba(self, X: pd.DataFrame) -> np.ndarray:
        preds = self.predict(X)
        proba = np.zeros((len(preds), 2))
        proba[np.arange(len(preds)), preds] = 1.0
        return proba
