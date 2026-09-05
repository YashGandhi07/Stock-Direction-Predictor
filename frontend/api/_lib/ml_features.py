"""Leakage-safe feature engineering for serving predictions.

Mirrors backend/ml/features/{indicators,build}.py exactly. Duplicated (not
imported) on purpose: this is the serving-side copy, deployed with the
Vercel function, decoupled from the training pipeline's source tree the
same way a real production system separates a training repo from a serving
image. Keep the two in sync by hand if the feature set changes.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def sma(close: pd.Series, window: int) -> pd.Series:
    return close.rolling(window, min_periods=window).mean()


def ema(close: pd.Series, span: int) -> pd.Series:
    return close.ewm(span=span, adjust=False, min_periods=span).mean()


def rsi(close: pd.Series, window: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / window, adjust=False, min_periods=window).mean()
    avg_loss = loss.ewm(alpha=1 / window, adjust=False, min_periods=window).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))


def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    fast_ema = ema(close, fast)
    slow_ema = ema(close, slow)
    macd_line = fast_ema - slow_ema
    signal_line = macd_line.ewm(span=signal, adjust=False, min_periods=signal).mean()
    hist = macd_line - signal_line
    return pd.DataFrame({"macd": macd_line, "macd_signal": signal_line, "macd_hist": hist})


def bollinger_bands(close: pd.Series, window: int = 20, num_std: float = 2.0) -> pd.DataFrame:
    mid = sma(close, window)
    std = close.rolling(window, min_periods=window).std()
    upper = mid + num_std * std
    lower = mid - num_std * std
    pct_b = (close - lower) / (upper - lower)
    bandwidth = (upper - lower) / mid
    return pd.DataFrame(
        {"bb_mid": mid, "bb_upper": upper, "bb_lower": lower, "bb_pct_b": pct_b, "bb_bandwidth": bandwidth}
    )


def lagged_returns(close: pd.Series, lags: tuple[int, ...] = (1, 2, 3, 5, 10)) -> pd.DataFrame:
    ret = close.pct_change()
    out = {f"ret_lag_{lag}": ret.shift(lag - 1) for lag in lags}
    return pd.DataFrame(out)


def rolling_volatility(close: pd.Series, windows: tuple[int, ...] = (5, 10, 20)) -> pd.DataFrame:
    ret = close.pct_change()
    out = {f"volatility_{w}": ret.rolling(w, min_periods=w).std() for w in windows}
    return pd.DataFrame(out)


def volume_features(volume: pd.Series, windows: tuple[int, ...] = (5, 20)) -> pd.DataFrame:
    out = {}
    for w in windows:
        avg = volume.rolling(w, min_periods=w).mean()
        out[f"volume_ratio_{w}"] = volume / avg
    return pd.DataFrame(out)


def build_features(prices: pd.DataFrame) -> pd.DataFrame:
    """prices must have columns: close, volume (case-sensitive lowercase)."""
    close = prices["close"]
    parts = [
        pd.DataFrame(
            {
                "sma_5": sma(close, 5),
                "sma_10": sma(close, 10),
                "sma_20": sma(close, 20),
                "sma_50": sma(close, 50),
                "close_over_sma_20": close / sma(close, 20),
                "close_over_sma_50": close / sma(close, 50),
                "rsi_14": rsi(close, 14),
            }
        ),
        macd(close),
        bollinger_bands(close),
        lagged_returns(close),
        rolling_volatility(close),
        volume_features(prices["volume"]),
    ]
    return pd.concat(parts, axis=1)
