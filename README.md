# Stock Direction Predictor

A full-stack machine learning project that predicts whether a stock will go up
or down over the next 1, 5 or 30 days, for seven large companies. It covers the
whole pipeline: market data, features that cannot see the future, time-series
validation, serving, and a live record of forecasts.

The models barely beat a naive baseline, which is the expected result in a
market that is close to efficient. **Not investment advice.**

Live app: https://frontend-gamma-black-89.vercel.app

![Dashboard screenshot](docs/dashboard-screenshot.png)

## Results

An accuracy means little without something to compare it with, so I test every
model against a naive rule: tomorrow goes the way today did. Validation is
walk-forward with an expanding window. Ordinary k-fold would train on the future
and inflate the numbers.

Mean cross-validated accuracy over the seven companies:

| Horizon | Naive | Logistic regression | Random forest |
|---|---:|---:|---:|
| 1 day | 49.1% | 51.4% | 50.2% |
| 5 days | 49.7% | 51.7% | 49.9% |
| 30 days | 50.2% | 50.5% | 44.1% |

Logistic regression was the best of the three in 13 of the 21 combinations of
company and horizon, the naive rule in 6 and random forest in 2. Random forest
overfits most at 30 days. The best model is chosen on the same folds that are
reported, so its score is slightly optimistic. The dashboard shows the
accuracy next to every prediction.

## How it's put together

Two halves: a training pipeline that runs locally, and a live app on
Vercel that only ever *serves* whatever the training pipeline produced.

```
backend/                   Training pipeline (run locally, not deployed)
  ml/data/loader.py           Pulls OHLCV history from Yahoo Finance (yfinance), caches as parquet
  ml/features/                Leakage-safe technical indicators (RSI, MACD, Bollinger Bands,
                               lagged returns, rolling volatility, volume ratios)
  ml/training/
    splits.py                 Walk-forward (expanding-window) CV
    train.py                  Trains naive / logistic regression / random forest per
                               ticker×horizon, picks the winner, saves versioned artifacts
  tests/                      pytest suite, including a leakage regression test that
                               perturbs future rows and checks past features don't change

frontend/                  Live app, deployed on Vercel
  index.html                  Landing page
  dashboard.html + app.js     The TradingView-style dashboard
  api/refresh.ts   (Node)     Cron-triggered: pulls live prices/financials/earnings from
                               Yahoo Finance, upserts into Postgres (Neon)
  api/companies.ts (Node)     Key-gated public API serving that data
  api/dashboard-companies.ts  Same-origin proxy the dashboard actually calls (no key
                               needed in the browser)
  api/predict.py   (Python)   Loads trained model artifacts, scores live data, returns
                               predictions + explanations. Never retrains on request.
  api/dashboard-predict.py    Same-origin proxy for predictions, mirrors the pattern above
  api/_lib/db.ts               Neon Postgres client (companies table: typed price/scalar
                               columns + JSONB for chart series, financials, news)
  api/_lib/models/             The 21 trained model artifacts, bundled into the deployment
  api/_lib/explain.py          Per-prediction feature attribution (see below)
```

```mermaid
flowchart LR
  Y[Yahoo Finance] --> T[Training, run locally]
  T -->|21 models| P[Prediction functions]
  Y -->|completed daily closes| P
  Y --> R[Twice-daily refresh]
  R --> D[(Postgres)]
  D --> C[Company data functions]
  P --> W[Dashboard]
  C --> W
  T --> L[Forecast log, scored later]
```

## Explaining predictions

Every prediction shows what drove it. The `shap` package would add about 150 MB
of dependencies to a serverless function with a size limit, so the explanations
are computed directly:

- **Logistic regression**: exact closed-form linear decomposition
  (`contribution = coef × scaled_x`).
- **Random forest**: the model's built-in impurity-based feature
  importance, labelled as *global*, not per prediction.
- **Naive baseline**: trivial, since it only looks at one feature
  (yesterday's return).

## Checking the data

I cross-checked the financials on the dashboard against SEC EDGAR
filings (`data.sec.gov`) instead of trusting the Yahoo Finance
API. 24 of 28 quarters matched exactly to the dollar; the rest were
explainable (a company's fiscal Q4 sometimes only gets reported annually
via 10-K, not as its own 10-Q). The check caught two bugs:

- The debt/coverage chart was showing fabricated numbers (arbitrary
  multipliers of revenue/net income), replaced with real balance-sheet
  and cash-flow data.
- The quarterly income statement was stale for the most recent quarter on
  some tickers, fixed by combining two Yahoo Finance endpoints and using
  whichever one had the current quarter.

## Live track record

[`track_record/`](track_record/) holds forecasts that a scheduled job
commits before their outcome is known, then scores against always predicting
"up". Cross-validation can flatter a model; a forecast in git history from
before the market opened cannot.

## Keeping data fresh

Two Vercel cron jobs refresh prices, financials and earnings: at 13:00 UTC on
weekdays, before the market opens, and at 21:00 UTC every day.

## Known limitations

- Accuracy is close to a coin flip (see [Results](#results)).
- Prices come from Yahoo Finance's unofficial interface. It can change or
  throttle without notice, and the dashboard then shows its last saved data.
- XGBoost and LightGBM can be trained but aren't served: XGBoost pushed the
  Python function to 666 MB, over Vercel's 500 MB limit. The live app uses the
  naive rule, logistic regression and random forest.
- `/api/predict` and `/api/companies` need an `x-api-key` header (checked
  against `API_SECRET`) to hit them directly. The dashboard itself never
  sends a key. It calls `/api/dashboard-predict` and
  `/api/dashboard-companies` instead, same-origin proxies that run the
  same logic server-side, so the key never has to touch the browser.

## Running it locally

**Backend (training):**
```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m backend.ml.training.train --ticker AAPL --horizon 1 5 30
```

**Tests:**
```bash
python -m pytest backend/tests -q          # leakage, labels, forecast log, served = trained inputs
cd frontend && npm ci && npm run typecheck && npm test
```

**Frontend (app):**
```bash
cd frontend
npm install
vercel env pull .env.local          # DATABASE_URL, API_SECRET, etc.
node --env-file=.env.local scripts/migrate.mjs   # creates the companies table if missing
vercel dev
```
