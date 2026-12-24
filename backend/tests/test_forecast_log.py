from datetime import datetime, time

import joblib
import pandas as pd
import pytest

from backend.ml.evaluation import forecast_log as fl
from backend.ml.features.build import build_features
from backend.ml.models.registry import NaiveBaseline
from backend.tests.test_no_leakage import _make_prices

FRIDAY = pd.Timestamp("2026-12-18")
MIDDAY = datetime(2026, 12, 23, 12, 0, tzinfo=fl.NEW_YORK)
EVENING = datetime(2026, 12, 23, 18, 0, tzinfo=fl.NEW_YORK)


def _evening_after(frame):
    return datetime.combine(frame.index[-1].date(), time(18, 0), fl.NEW_YORK)


@pytest.fixture
def prices(tmp_path, monkeypatch):
    frame = _make_prices(120)[["close", "volume"]]
    model = NaiveBaseline().fit(None, None)
    artifact = {"model": model, "feature_cols": list(build_features(frame).columns), "model_name": "naive"}
    for ticker in fl.TICKERS:
        for horizon in fl.DEFAULT_HORIZONS:
            joblib.dump(artifact, tmp_path / f"{ticker}_h{horizon}.joblib")
    monkeypatch.setattr(fl, "MODELS_DIR", tmp_path)
    return {ticker: frame for ticker in fl.TICKERS}


def _until(prices, n):
    return {ticker: frame.iloc[:n] for ticker, frame in prices.items()}


def test_records_each_session_once(prices):
    now = _evening_after(prices["AAPL"])
    first = fl.update(fl.load_log(fl.ROOT / "missing.csv"), prices, now)
    second = fl.update(first, prices, now)

    assert len(first) == len(fl.TICKERS) * len(fl.DEFAULT_HORIZONS)
    assert first["actual_up"].isna().all()
    assert second.equals(first)


def test_scores_only_forecasts_whose_horizon_has_passed(prices):
    known = _until(prices, 100)
    log = fl.update(fl.load_log(fl.ROOT / "missing.csv"), known, _evening_after(known["AAPL"]))

    scored = fl.score(log, _until(prices, 105))

    close = prices["AAPL"]["close"]
    aapl = scored[scored["ticker"] == "AAPL"].set_index("horizon_days")["actual_up"]
    assert aapl[1] == int(close.iloc[100] > close.iloc[99])
    assert aapl[5] == int(close.iloc[104] > close.iloc[99])
    assert pd.isna(aapl[30])


@pytest.mark.parametrize(
    ("now", "allowed"),
    [
        (datetime(2026, 12, 18, 18, 0, tzinfo=fl.NEW_YORK), True),
        (datetime(2026, 12, 20, 12, 0, tzinfo=fl.NEW_YORK), True),  # Sunday
        (datetime(2026, 12, 21, 9, 29, tzinfo=fl.NEW_YORK), True),
        (datetime(2026, 12, 21, 9, 30, tzinfo=fl.NEW_YORK), False),  # Monday's open
        (datetime(2026, 12, 21, 18, 0, tzinfo=fl.NEW_YORK), False),
    ],
)
def test_a_friday_forecast_is_allowed_only_before_monday_opens(now, allowed):
    assert fl.outcome_unseen(FRIDAY, now) is allowed


def test_late_run_records_nothing(prices):
    late = _evening_after(prices["AAPL"]) + pd.offsets.BDay(1)

    assert fl.update(fl.load_log(fl.ROOT / "missing.csv"), prices, late).empty


def test_ignores_todays_bar_until_the_close_has_settled():
    index = pd.to_datetime(["2026-12-22", "2026-12-23"])
    frame = pd.DataFrame({"close": [1.0, 2.0], "volume": [1, 1]}, index=index)

    assert len(fl.completed_sessions(frame, MIDDAY)) == 1
    assert len(fl.completed_sessions(frame, EVENING)) == 2


def test_log_survives_a_round_trip_to_disk(prices, tmp_path):
    known = _until(prices, 100)
    now = _evening_after(known["AAPL"])
    log = fl.score(fl.update(fl.load_log(tmp_path / "none.csv"), known, now), prices)
    log.to_csv(tmp_path / "log.csv", index=False)

    assert fl.update(fl.load_log(tmp_path / "log.csv"), known, now).equals(log)


def test_summary_compares_the_model_with_always_up():
    log = pd.DataFrame(
        [["2026-12-01", t, 1, "naive", up, 0.5, actual] for t, up, actual in [("A", 1, 1), ("B", 0, 1)]],
        columns=fl.COLUMNS,
    ).astype({"actual_up": "Int64"})

    assert "| 1d | 2 | 0 | 50.0% | 100.0% |" in fl.summarize(log)
