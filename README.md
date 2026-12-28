# Stock Direction Predictor

A full-stack ML project that predicts whether a stock goes up or down over
the next 1, 5, or 30 days, for seven major companies. Built to practice
doing an ML pipeline the right way instead of just training a model and
calling it done: real market data, features that don't leak the future
into the past, proper time-series validation, and a naive baseline that
every "smarter" model actually has to beat.

The models barely beat that baseline. That result is expected, and it's
the actual point of the project: showing the evaluation honestly instead
of chasing a good-looking accuracy number.

**Not investment advice.** This project is about doing the evaluation
honestly, not about claiming it beats the market.

Live app: https://frontend-gamma-black-89.vercel.app

![Dashboard screenshot](docs/dashboard-screenshot.png)

## Why the naive baseline matters

Stock prediction is close to a coin flip because markets are already close
to efficient. It's easy to make a model look good by accident. A 65%
"accuracy" headline means nothing if a trivial "tomorrow looks like today"
rule already gets 55%. So every model here is compared against exactly
that naive rule, using walk-forward (expanding-window) cross-validation
instead of normal k-fold, since k-fold would leak future data into
training and quietly inflate the numbers.

Across all 21 ticker x horizon combinations trained: the naive baseline
and logistic regression basically tie, both around 50-55% accuracy. Random
forest actually does *worse* than naive on the noisier 30-day horizon
(overfitting on limited samples). That's the correct outcome for a
near-efficient market, not a bug. The dashboard shows that CV accuracy
right next to every prediction so it's never hidden behind a
confident-looking number.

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

Every prediction shows *why* it was made, without pulling in the `shap`
package. Its `numba`/`llvmlite` dependencies are about 150MB, which risks
the same bundle-size problem that already ruled out shipping XGBoost (more
on that below). So instead:

- **Logistic regression**: exact closed-form linear decomposition
  (`contribution = coef × scaled_x`). This is mathematically the same
  thing `shap.LinearExplainer` would give for a linear model, just
  computed directly instead of through the library.
- **Random forest**: the model's built-in impurity-based feature
  importance, labeled honestly as *global* (not per-prediction)
  importance. Real per-instance Shapley values for trees need the Tree
  SHAP algorithm, which felt like overkill to hand-implement here.
- **Naive baseline**: trivial, since it only looks at one feature
  (yesterday's return).

## Making sure the data is actually right

The financials shown on the dashboard were cross-checked against real SEC
EDGAR filings (`data.sec.gov`) instead of just trusting the Yahoo Finance
API. 24 of 28 quarters matched exactly to the dollar; the rest were
explainable (a company's fiscal Q4 sometimes only gets reported annually
via 10-K, not as its own 10-Q). That check actually caught two real bugs:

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

Two daily Vercel cron jobs (pre-market ~9am ET, post-close ~4pm ET)
refresh everything automatically, so nothing needs to be done by hand for
the data to stay current.

## What this doesn't do well

- Accuracy is genuinely mediocre (~50-55%). That's the honest result of a
  hard problem, not a bug to fix.
- Prices come from Yahoo Finance's unofficial interface. It can change or
  throttle without notice, and the dashboard then shows its last saved data.
- XGBoost and LightGBM were in the original model comparison but aren't
  served live. `xgboost`'s compiled dependency alone pushed the Vercel
  Python function bundle to 666MB (over the 500MB limit), for a model that
  only won 4 of 21 comparisons anyway. So serving is sklearn-only (naive /
  logistic regression / random forest).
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
