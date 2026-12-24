"""Assemble the full leakage-safe feature matrix and multi-horizon labels."""
from __future__ import annotations

import pandas as pd

from . import indicators as ind

DEFAULT_HORIZONS = (1, 5, 30)


def build_features(prices: pd.DataFrame) -> pd.DataFrame:
    """Build the feature matrix from raw OHLCV `prices` (indexed by date, ascending).

    Every column here is computable using only data through the row's own date.
    """
    close = prices["close"]

    parts = [
        pd.DataFrame(
            {
                "sma_5": ind.sma(close, 5),
                "sma_10": ind.sma(close, 10),
                "sma_20": ind.sma(close, 20),
                "sma_50": ind.sma(close, 50),
                "close_over_sma_20": close / ind.sma(close, 20),
                "close_over_sma_50": close / ind.sma(close, 50),
                "rsi_14": ind.rsi(close, 14),
            }
        ),
        ind.macd(close),
        ind.bollinger_bands(close),
        ind.lagged_returns(close),
        ind.rolling_volatility(close),
        ind.volume_features(prices["volume"]),
    ]
    features = pd.concat(parts, axis=1)
    return features


def build_labels(prices: pd.DataFrame, horizons: tuple[int, ...] = DEFAULT_HORIZONS) -> pd.DataFrame:
    """Direction label(t, h) = 1 if close(t+h) > close(t) else 0.

    The last h rows have no close(t+h) yet, so their label is missing (<NA>),
    not 0: comparing against NaN is False, which would read as "down".

    This uses FUTURE data by construction -- that's the point, it's the target,
    not a feature. It must never be joined back into the feature matrix as an
    input column.
    """
    close = prices["close"]
    labels = {}
    for h in horizons:
        future_close = close.shift(-h)
        direction = (future_close > close).astype("Int64")
        labels[f"target_{h}d"] = direction.where(future_close.notna())
    return pd.DataFrame(labels)


def build_dataset(prices: pd.DataFrame, horizons: tuple[int, ...] = DEFAULT_HORIZONS) -> pd.DataFrame:
    """Full dataset: features + targets, aligned on date. Rows with any NaN feature
    (warm-up period) or missing target (tail, since future close doesn't exist yet)
    are dropped.
    """
    features = build_features(prices)
    labels = build_labels(prices, horizons)
    dataset = pd.concat([features, labels], axis=1)
    return dataset.dropna()
