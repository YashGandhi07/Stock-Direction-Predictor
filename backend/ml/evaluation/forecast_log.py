"""Live forecast log: record predictions before their outcome exists, then score them.

Cross-validation can be tuned, even by accident. A forecast committed to git
before the market opens cannot. Each run is idempotent: it scores forecasts
whose outcome is now known, records any missing forecast for the latest
completed session, and rewrites files only when something changed.

Usage:
    python -m backend.ml.evaluation.forecast_log            # update track_record/
    python -m backend.ml.evaluation.forecast_log --dry-run  # print, write nothing
"""
from __future__ import annotations

import argparse
from datetime import datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

import joblib
import pandas as pd
import yfinance as yf

from backend.ml.features.build import DEFAULT_HORIZONS, build_features

ROOT = Path(__file__).resolve().parents[3]
MODELS_DIR = ROOT / "models"
LOG_PATH = ROOT / "track_record" / "forecasts.csv"
SUMMARY_PATH = ROOT / "track_record" / "README.md"

TICKERS = ("AAPL", "AMZN", "GOOGL", "META", "MSFT", "NVDA", "TSLA")
KEY = ["as_of", "ticker", "horizon_days"]
COLUMNS = [*KEY, "model", "predicted_up", "probability_up", "actual_up"]

NEW_YORK = ZoneInfo("America/New_York")
SESSION_OPEN = time(9, 30)
CLOSE_SETTLED = time(16, 30)


def outcome_unseen(as_of: pd.Timestamp, now: datetime) -> bool:
    """True until the next session could have opened.

    Scheduled runs can start hours late. Skipping a day is fine; logging a
    "forecast" after trading has resumed is not. Holidays count as sessions,
    which can only skip a forecast, never leak one.
    """
    next_open = datetime.combine((as_of + pd.offsets.BDay(1)).date(), SESSION_OPEN, NEW_YORK)
    return now < next_open


def completed_sessions(prices: pd.DataFrame, now: datetime) -> pd.DataFrame:
    """Drop today's bar until the closing price has settled."""
    local = now.astimezone(NEW_YORK)
    today = pd.Timestamp(local.date())
    last_complete = today if local.time() >= CLOSE_SETTLED else today - pd.Timedelta(days=1)
    return prices[prices.index <= last_complete].dropna(subset=["close"])


def score(log: pd.DataFrame, prices: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Fill in actual_up for every forecast whose horizon has passed."""
    log = log.copy()
    for row in log[log["actual_up"].isna()].itertuples():
        close = prices[row.ticker]["close"]
        start = close.index.get_indexer([pd.Timestamp(row.as_of)])[0]
        end = start + row.horizon_days
        if start >= 0 and end < len(close):
            log.loc[row.Index, "actual_up"] = int(close.iloc[end] > close.iloc[start])
    return log


def forecast(ticker: str, prices: pd.DataFrame, horizon: int) -> dict:
    artifact = joblib.load(MODELS_DIR / f"{ticker}_h{horizon}.joblib")
    latest = build_features(prices)[artifact["feature_cols"]].iloc[[-1]]
    if latest.isna().any(axis=None):
        raise ValueError(f"{ticker}: not enough price history to compute features")
    probability_up = float(artifact["model"].predict_proba(latest)[0][1])
    return {
        "as_of": latest.index[0].date().isoformat(),
        "ticker": ticker,
        "horizon_days": horizon,
        "model": artifact["model_name"],
        "predicted_up": int(artifact["model"].predict(latest)[0]),
        "probability_up": round(probability_up, 4),
        "actual_up": pd.NA,
    }


def record(
    log: pd.DataFrame, prices: dict[str, pd.DataFrame], now: datetime, allow_late: bool = False
) -> pd.DataFrame:
    """Append the latest session's forecasts, never replacing an existing one."""
    logged = set(log[KEY].itertuples(index=False, name=None))
    open_tickers = [t for t in TICKERS if allow_late or outcome_unseen(prices[t].index[-1], now)]
    rows = [forecast(ticker, prices[ticker], h) for ticker in open_tickers for h in DEFAULT_HORIZONS]
    new = [row for row in rows if tuple(row[k] for k in KEY) not in logged]
    if not new:
        return log
    combined = pd.DataFrame(log.to_dict("records") + new, columns=COLUMNS)
    return combined.astype({"actual_up": "Int64"}).sort_values(KEY, ignore_index=True)


def summarize(log: pd.DataFrame) -> str:
    scored = log.dropna(subset=["actual_up"])
    lines = [
        "# Live forecast record",
        "",
        "Every forecast in [`forecasts.csv`](forecasts.csv) was committed before its outcome was known.",
        "`Always up` is the accuracy of predicting \"up\" every time: the bar a useful model has to clear.",
        "",
        "| Horizon | Scored | Waiting | Model accuracy | Always up |",
        "|---|---:|---:|---:|---:|",
    ]
    for horizon in DEFAULT_HORIZONS:
        done = scored[scored["horizon_days"] == horizon]
        waiting = int((log["horizon_days"] == horizon).sum()) - len(done)
        if done.empty:
            model, always_up = "-", "-"
        else:
            model = f"{(done['predicted_up'] == done['actual_up']).mean():.1%}"
            always_up = f"{done['actual_up'].mean():.1%}"
        lines.append(f"| {horizon}d | {len(done)} | {waiting} | {model} | {always_up} |")
    lines += [
        "",
        "Forecasts for different tickers on the same day, and overlapping 5- and 30-day windows, are not",
        "independent, so treat small samples with caution. Not investment advice.",
        "",
    ]
    return "\n".join(lines)


def load_log(path: Path = LOG_PATH) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=COLUMNS).astype({"actual_up": "Int64"})
    return pd.read_csv(path, dtype={"as_of": str, "actual_up": "Int64"})


def fetch_prices(ticker: str, now: datetime) -> pd.DataFrame:
    # Unadjusted closes, as in training (backend/ml/data/loader.py).
    raw = yf.download(ticker, period="1y", interval="1d", auto_adjust=False, progress=False)
    if raw is None or raw.empty:
        raise RuntimeError(f"no price data returned for {ticker}")
    if isinstance(raw.columns, pd.MultiIndex):
        raw.columns = raw.columns.get_level_values(0)
    prices = raw.rename(columns={"Close": "close", "Volume": "volume"})[["close", "volume"]]
    prices.index = pd.DatetimeIndex(prices.index).tz_localize(None).normalize()
    return completed_sessions(prices.sort_index(), now)


def update(
    log: pd.DataFrame, prices: dict[str, pd.DataFrame], now: datetime, allow_late: bool = False
) -> pd.DataFrame:
    return record(score(log, prices), prices, now, allow_late)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="print the result without writing files")
    args = parser.parse_args()

    now = datetime.now(NEW_YORK)
    log = load_log()
    prices = {ticker: fetch_prices(ticker, now) for ticker in TICKERS}
    # A dry run writes nothing, so it may run the models at any time of day.
    updated = update(log, prices, now, allow_late=args.dry_run)

    newly_scored = int(updated["actual_up"].notna().sum() - log["actual_up"].notna().sum())
    print(f"{len(updated) - len(log)} forecasts recorded, {newly_scored} scored")
    if args.dry_run:
        print(updated.tail(len(TICKERS) * len(DEFAULT_HORIZONS)).to_string(index=False))
    elif not updated.equals(log):
        LOG_PATH.parent.mkdir(exist_ok=True)
        updated.to_csv(LOG_PATH, index=False)
        SUMMARY_PATH.write_text(summarize(updated))


if __name__ == "__main__":
    main()
