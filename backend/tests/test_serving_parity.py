"""The deployed app carries its own copy of the feature code. If the two drift,
live predictions are scored on features the models were never trained on.
"""
import importlib
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
import pytest

from backend.ml.evaluation import forecast_log
from backend.ml.features.build import build_features
from backend.tests.test_no_leakage import _make_prices

API = Path(__file__).resolve().parents[2] / "frontend" / "api"


@pytest.fixture
def serving(monkeypatch):
    monkeypatch.syspath_prepend(str(API))
    yield importlib.import_module
    for name in [n for n in sys.modules if n.split(".")[0] == "_lib"]:
        del sys.modules[name]


def test_serving_features_match_training_features(serving):
    prices = _make_prices()

    served = serving("_lib.ml_features").build_features(prices[["close", "volume"]])

    pd.testing.assert_frame_equal(served, build_features(prices))


@pytest.mark.parametrize("hour", [12, 18])
def test_serving_scores_the_same_prices_as_the_forecast_log(serving, monkeypatch, hour):
    """Unadjusted closes, and never a bar whose session is still open."""
    core = serving("_lib.predict_core")
    index = pd.to_datetime(["2026-12-21", "2026-12-22", "2026-12-23"])

    def download(*_args, auto_adjust, **_kwargs):
        close = [9.0, 9.0, 9.0] if auto_adjust else [10.0, 11.0, 12.0]
        return pd.DataFrame({"Close": close, "Volume": [1, 2, 3]}, index=index)

    monkeypatch.setattr(core.yf, "download", download)
    now = datetime(2026, 12, 23, hour, 0, tzinfo=forecast_log.NEW_YORK)

    served = core.fetch_prices("AAPL", now)

    pd.testing.assert_frame_equal(served, forecast_log.fetch_prices("AAPL", now))
    assert list(served["close"]) == ([10.0, 11.0] if hour == 12 else [10.0, 11.0, 12.0])


def test_the_baseline_reports_no_confidence(serving, monkeypatch):
    core = serving("_lib.predict_core")
    from backend.ml.models.registry import NaiveBaseline

    prices = _make_prices()[["close", "volume"]]
    entry = {"model": NaiveBaseline().fit(None, None), "feature_cols": list(build_features(prices).columns),
             "meta": {"best_model": "naive"}}
    monkeypatch.setattr(core, "fetch_prices", lambda *_: prices)
    monkeypatch.setattr(core, "_load_artifact", lambda *_: entry)

    predictions = core._predict_ticker("AAPL")

    assert len(predictions) == len(core.HORIZONS)
    assert {p["confidence"] for p in predictions} == {None}
