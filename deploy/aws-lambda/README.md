# AWS Lambda deployment (prediction endpoints only)

Ports `frontend/api/predict.py` and `frontend/api/dashboard-predict.py` to
AWS Lambda + API Gateway. Everything else stays on Vercel:
`companies.ts`/`refresh.ts` (TypeScript, talk to Neon Postgres) and the
`/api/refresh` cron keep running there as-is. This is a split stack, not a
full migration — see the root README/project notes for why.

## Why a container image, not a zip

`numpy` + `pandas` + `scikit-learn` + `yfinance` (+ transitive deps) don't
reliably fit under Lambda's 250MB *unzipped* package-size limit for zip
deployments. A container image (via ECR) has a 10GB limit instead, so that's
what `Dockerfile`/`deploy.sh` build. This doesn't change pricing tier —
Lambda's compute/request free tier applies the same way regardless of
packaging type.

## Why no Mangum

`predict.py`/`dashboard-predict.py` are raw `http.server.BaseHTTPRequestHandler`
subclasses, not ASGI apps — Mangum only adapts ASGI (FastAPI/Starlette), so
it doesn't apply here. `handler.py` instead implements direct API Gateway
HTTP API (payload format 2.0) handlers: `event` dict in, response dict out.

## What this actually costs

| Resource | Always-free tier | Notes |
|---|---|---|
| Lambda | 1M requests + 400,000 GB-s compute / month, forever | This workload (low traffic, ~1-3s/invocation) stays well inside it |
| API Gateway (HTTP API) | **1M requests/month for 12 months only**, then $1.00/million | Not perpetually free — if your AWS account is past its 12-month window, budget for this. A Lambda Function URL is a free alternative if you'd rather skip API Gateway; ask if you want that swapped in instead |
| ECR (private repo) | 500MB-month storage for 12 months, then ~$0.10/GB-month | This image is ~250-400MB compressed → a few cents/month after year 1 |
| CloudWatch Logs | 5GB ingestion + storage/month, forever | Lambda's default logs; negligible at this volume |

Net: **effectively free for the first 12 months**, and a couple dollars a
month at most afterward even without a free tier, at hobby-project traffic.
The budget alert below catches it either way if something misbehaves (e.g.
a retry loop hammering the endpoint).

## Prerequisites

1. **AWS CLI**, configured with credentials that can create IAM roles,
   Lambda functions, ECR repos, and API Gateway APIs:
   ```
   brew install awscli
   aws configure   # or: aws configure sso
   ```
2. **Docker** running locally (already installed on this machine).
3. An AWS account. If you don't already have an IAM user/role for this
   (vs. using the root account, which you shouldn't for day-to-day CLI use),
   create one in the IAM console with `AdministratorAccess` scoped to a
   throwaway/personal account, or a narrower policy covering
   `lambda:*`, `apigateway:*` (or `apigatewayv2:*`), `ecr:*`,
   `iam:CreateRole`/`AttachRolePolicy`/`GetRole`/`DeleteRole`/`DetachRolePolicy`,
   `sts:GetCallerIdentity`, and `budgets:ModifyBudget`.

## Order of operations

```bash
cd deploy/aws-lambda

# 1. Billing alert FIRST, before anything is deployed
ALERT_EMAIL=you@example.com ./budget-alert.sh
# optional: BUDGET_LIMIT_USD=5 ALERT_EMAIL=you@example.com ./budget-alert.sh

# 2. (optional) build + smoke-test the image locally before pushing to AWS
docker build --platform linux/amd64 -t stock-predictor:latest .
./local-test.sh dashboard_predict            # expect a predictions JSON body
./local-test.sh predict                      # no key -> expect 401
./local-test.sh predict test-key             # matches the test API_SECRET local-test.sh sets

# 3. Deploy to AWS (builds+pushes the image, creates everything, prints the URL)
API_SECRET=<pick a real secret, matching what api/predict.py callers will send> ./deploy.sh

# 4. Confirm the AWS deployment matches the live Vercel one
python3 compare_endpoints.py https://<api-id>.execute-api.us-east-1.amazonaws.com
```

`deploy.sh` is safe to re-run — it updates function code / creates only
what's missing, so use it for redeploys after model retraining or code
changes too.

## Testing against production inputs

`compare_endpoints.py` calls both `/dashboard-predict` endpoints (no auth
needed) and diffs every `(ticker, horizon)` prediction's direction and
confidence. They share the exact same `_lib/predict_core.py` logic — staged
into the Docker build straight from `frontend/api/_lib`, not reimplemented —
so calls made close together should match exactly. Both pull live market
data via `yfinance`, so a mismatch on calls made minutes apart isn't
necessarily a bug; rerun both close together before treating a diff as real.
In practice the Vercel side is usually the stale one, not the timing of your
own request: it serves `Cache-Control: max-age=1800` responses from Vercel's
edge cache, so "back to back" calls can still compare a fresh AWS prediction
against a Vercel one generated up to 30 minutes earlier. Check each
response's `generatedAt` field before concluding there's a real bug.

To test the key-gated `/predict` endpoint directly:
```bash
curl -H "x-api-key: <your API_SECRET>" https://<api-id>.execute-api.us-east-1.amazonaws.com/predict
```

## Cleanup

```bash
./teardown.sh
```

Deletes the API, both Lambda functions, the ECR repo (and its images), and
the IAM role. Leaves the budget alert in place (harmless to keep); the
script prints the one command to remove that too if you want a clean slate.
