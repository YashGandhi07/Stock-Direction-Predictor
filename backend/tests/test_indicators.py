import numpy as np
import pandas as pd
import pytest

from backend.ml.features import indicators as ind


@pytest.fixture
def close():
    rng = np.random.default_rng(1)
    return pd.Series(100 + np.cumsum(rng.normal(0, 1, 100)))


def test_sma_matches_manual_mean(close):
    result = ind.sma(close, 5)
    assert np.isclose(result.iloc[10], close.iloc[6:11].mean())


def test_rsi_bounded_0_100(close):
    result = ind.rsi(close, 14).dropna()
    assert (result >= 0).all() and (result <= 100).all()


def test_macd_columns(close):
    result = ind.macd(close)
    assert set(result.columns) == {"macd", "macd_signal", "macd_hist"}
    assert np.allclose(
        (result["macd"] - result["macd_signal"]).dropna(),
        result["macd_hist"].dropna(),
    )


def test_bollinger_band_ordering(close):
    result = ind.bollinger_bands(close).dropna()
    assert (result["bb_upper"] >= result["bb_mid"]).all()
    assert (result["bb_mid"] >= result["bb_lower"]).all()


def test_lagged_returns_lag_1_is_most_recent_realized_return(close):
    ret = close.pct_change()
    lagged = ind.lagged_returns(close, lags=(1,))
    pd.testing.assert_series_equal(
        lagged["ret_lag_1"], ret, check_names=False
    )
