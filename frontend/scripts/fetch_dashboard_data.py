"""Pull real market data for the frontend dashboard (static JSON, no backend needed to view the UI).

Run with the system python3 (has pandas/yfinance already):
    python3 frontend/scripts/fetch_dashboard_data.py
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import yfinance as yf

OUT_DIR = Path(__file__).resolve().parents[1] / "public" / "data"
OUT_DIR.mkdir(parents=True, exist_ok=True)

COMPANIES = [
    {"ticker": "AMZN", "name": "Amazon.com, Inc.", "domain": "amazon.com", "exchange": "Nasdaq Stock Market", "color": "#ff9900", "initial": "a"},
    {"ticker": "AAPL", "name": "Apple Inc.", "domain": "apple.com", "exchange": "Nasdaq Stock Market", "color": "#a3aaae", "initial": ""},
    {"ticker": "MSFT", "name": "Microsoft Corporation", "domain": "microsoft.com", "exchange": "Nasdaq Stock Market", "color": "#00a4ef", "initial": "M"},
    {"ticker": "GOOGL", "name": "Alphabet Inc.", "domain": "abc.xyz", "exchange": "Nasdaq Stock Market", "color": "#4285f4", "initial": "G"},
    {"ticker": "NVDA", "name": "NVIDIA Corporation", "domain": "nvidia.com", "exchange": "Nasdaq Stock Market", "color": "#76b900", "initial": "N"},
    {"ticker": "TSLA", "name": "Tesla, Inc.", "domain": "tesla.com", "exchange": "Nasdaq Stock Market", "color": "#e82127", "initial": "T"},
    {"ticker": "META", "name": "Meta Platforms, Inc.", "domain": "meta.com", "exchange": "Nasdaq Stock Market", "color": "#0866ff", "initial": "∞"},
]

RANGE_SPECS = {
    "1day": ("2d", "5m"),
    "5days": ("5d", "15m"),
    "1month": ("1mo", "1d"),
    "6months": ("6mo", "1d"),
    "ytd": ("ytd", "1d"),
    "1year": ("1y", "1d"),
    "5years": ("5y", "1wk"),
    "alltime": ("max", "1mo"),
}


def pct_change(series: pd.Series) -> float:
    series = series.dropna()
    if len(series) < 2:
        return 0.0
    return float((series.iloc[-1] / series.iloc[0] - 1) * 100)


def series_points(df: pd.DataFrame) -> list[list]:
    closes = df["Close"].dropna()
    return [[int(ts.timestamp() * 1000), round(float(v), 4)] for ts, v in closes.items()]


def build_company(spec: dict) -> dict:
    ticker = spec["ticker"]
    print(f"Fetching {ticker}...")
    tk = yf.Ticker(ticker)

    hist_daily = tk.history(period="5y", interval="1d", auto_adjust=True)
    last_close = float(hist_daily["Close"].iloc[-1])
    prev_close = float(hist_daily["Close"].iloc[-2])
    change = last_close - prev_close
    change_pct = change / prev_close * 100

    ranges = {}
    for key, (period, interval) in RANGE_SPECS.items():
        try:
            df = tk.history(period=period, interval=interval, auto_adjust=True)
            if df.empty:
                continue
            if key == "1day":
                # Keep only the most recent session so the "1 day" tab reflects
                # today's move, colored consistently with the header (vs prevClose)
                # rather than an arbitrary window start.
                last_date = df.index[-1].date()
                df = df[df.index.date == last_date]
                range_change_pct = round((df["Close"].iloc[-1] / prev_close - 1) * 100, 2)
            else:
                range_change_pct = round(pct_change(df["Close"]), 2)
            ranges[key] = {
                "points": series_points(df),
                "changePct": range_change_pct,
            }
        except Exception as e:
            print(f"  range {key} failed: {e}")

    try:
        info = tk.get_info()
    except Exception:
        info = {}

    quarterly_financials = {}
    try:
        qfin = tk.quarterly_financials
        if qfin is not None and not qfin.empty:
            cols = list(qfin.columns[:4])[::-1]
            revenue = [float(qfin.loc["Total Revenue", c]) if "Total Revenue" in qfin.index else None for c in cols]
            net_income = [float(qfin.loc["Net Income", c]) if "Net Income" in qfin.index else None for c in cols]
            labels = [f"Q{((c.month - 1) // 3) + 1} '{str(c.year)[2:]}" for c in cols]
            margin = [
                round((ni / rev * 100), 1) if rev else None
                for ni, rev in zip(net_income, revenue)
            ]
            quarterly_financials = {
                "labels": labels,
                "revenue": revenue,
                "netIncome": net_income,
                "netMarginPct": margin,
            }
    except Exception as e:
        print(f"  financials failed: {e}")

    news_items = []
    try:
        for item in (tk.news or [])[:6]:
            c = item.get("content", item)
            news_items.append(
                {
                    "title": c.get("title") or item.get("title", ""),
                    "publisher": (c.get("provider") or {}).get("displayName") or item.get("publisher", ""),
                }
            )
    except Exception as e:
        print(f"  news failed: {e}")

    return {
        "ticker": ticker,
        "name": spec["name"],
        "domain": spec["domain"],
        "exchange": spec["exchange"],
        "color": spec["color"],
        "initial": spec["initial"],
        "lastPrice": round(last_close, 2),
        "change": round(change, 2),
        "changePct": round(change_pct, 2),
        "asOf": datetime.now(timezone.utc).isoformat(),
        "ranges": ranges,
        "keyStats": {
            "marketCap": info.get("marketCap"),
            "dividendYield": info.get("dividendYield"),
            "peRatioTTM": info.get("trailingPE"),
            "epsTTM": info.get("trailingEps"),
            "revenueFY": info.get("totalRevenue"),
            "sharesFloat": info.get("floatShares"),
            "beta": info.get("beta"),
        },
        "financials": quarterly_financials,
        "news": news_items,
    }


def _sanitize(obj):
    """Recursively replace NaN/inf (not valid JSON) with None."""
    if isinstance(obj, float):
        if obj != obj or obj in (float("inf"), float("-inf")):  # NaN check without importing math
            return None
        return obj
    if isinstance(obj, dict):
        return {k: _sanitize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize(v) for v in obj]
    return obj


def main():
    companies = []
    for spec in COMPANIES:
        try:
            companies.append(build_company(spec))
        except Exception as e:
            print(f"FAILED {spec['ticker']}: {e}")

    clean = _sanitize(json.loads(json.dumps(companies, default=str)))
    (OUT_DIR / "companies.json").write_text(json.dumps(clean, indent=2))
    print(f"\nWrote {len(companies)} companies to {OUT_DIR / 'companies.json'}")


if __name__ == "__main__":
    main()
