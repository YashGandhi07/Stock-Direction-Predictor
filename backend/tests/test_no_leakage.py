"""Leakage regression tests.

The core invariant: mutating tomorrow's price must never change today's feature
values. If it does, the model is training on information it won't actually have
at prediction time, and every metric in the project is a lie.
"""
import numpy as np
import pandas as pd

from backend.ml.features.build import build_features


def _make_prices(n=200, seed=0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2020-01-01", periods=n, freq="B")
    close = 100 + np.cumsum(rng.normal(0, 1, n))
    close = np.maximum(close, 1.0)
    df = pd.DataFrame(
        {
            "open": close * (1 + rng.normal(0, 0.001, n)),
            "high": close * (1 + np.abs(rng.normal(0, 0.005, n))),
            "low": close * (1 - np.abs(rng.normal(0, 0.005, n))),
            "close": close,
            "adj_close": close,
            "volume": rng.integers(1_000_000, 5_000_000, n),
        },
        index=dates,
    )
    df.index.name = "date"
    return df


def test_perturbing_future_does_not_change_past_features():
    prices = _make_prices()
    features_before = build_features(prices)

    perturbed = prices.copy()
    cutoff = len(prices) // 2
    # Wildly change every row AFTER the cutoff.
    perturbed.iloc[cutoff:] = perturbed.iloc[cutoff:] * 5.0 + 1000

    features_after = build_features(perturbed)

    past_before = features_before.iloc[:cutoff]
    past_after = features_after.iloc[:cutoff]

    pd.testing.assert_frame_equal(past_before, past_after)


def test_perturbing_past_does_change_future_features():
    """Sanity check the test above isn't vacuous: rolling windows should be
    sensitive to real changes in their own history.
    """
    prices = _make_prices()
    features_before = build_features(prices)

    perturbed = prices.copy()
    perturbed.iloc[:10] = perturbed.iloc[:10] * 3.0

    features_after = build_features(perturbed)

    # sma_50 at row i (0-indexed) is the mean of rows i-49..i inclusive, so a
    # change to rows 0..9 only affects rows up through i=58 (window 9..58).
    assert not np.isclose(
        features_before["sma_50"].iloc[58], features_after["sma_50"].iloc[58]
    )
