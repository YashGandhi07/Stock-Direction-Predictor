"""Historical OHLCV data ingestion via yfinance, with a local parquet cache."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import yfinance as yf

RAW_DIR = Path(__file__).resolve().parents[3] / "data" / "raw"


def _cache_path(ticker: str) -> Path:
    return RAW_DIR / f"{ticker.upper()}.parquet"


def load_prices(ticker: str, start: str = "2005-01-01", end: str | None = None, refresh: bool = False) -> pd.DataFrame:
    """Return daily OHLCV data for `ticker`, using a local cache when available.

    Columns: open, high, low, close, adj_close, volume. Index: DatetimeIndex named 'date'.
    """
    cache = _cache_path(ticker)
    if cache.exists() and not refresh:
        df = pd.read_parquet(cache)
        return df

    raw = yf.download(ticker, start=start, end=end, auto_adjust=False, progress=False)
    if raw.empty:
        raise ValueError(f"No data returned for ticker {ticker!r}")

    if isinstance(raw.columns, pd.MultiIndex):
        raw.columns = raw.columns.get_level_values(0)

    df = raw.rename(
        columns={
            "Open": "open",
            "High": "high",
            "Low": "low",
            "Close": "close",
            "Adj Close": "adj_close",
            "Volume": "volume",
        }
    )[["open", "high", "low", "close", "adj_close", "volume"]]
    df.index.name = "date"
    df = df.sort_index()

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    df.to_parquet(cache)
    return df
