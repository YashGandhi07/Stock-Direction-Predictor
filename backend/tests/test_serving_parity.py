"""The deployed app carries its own copy of the feature code. If the two drift,
live predictions are scored on features the models were never trained on.
"""
import importlib.util
from pathlib import Path

import pandas as pd

from backend.ml.features.build import build_features
from backend.tests.test_no_leakage import _make_prices

SERVING_FEATURES = Path(__file__).resolve().parents[2] / "frontend" / "api" / "_lib" / "ml_features.py"


def _load_serving_module():
    spec = importlib.util.spec_from_file_location("serving_ml_features", SERVING_FEATURES)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_serving_features_match_training_features():
    prices = _make_prices()

    served = _load_serving_module().build_features(prices[["close", "volume"]])

    pd.testing.assert_frame_equal(served, build_features(prices))
