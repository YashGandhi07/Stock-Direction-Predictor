"""AWS Lambda handlers for the prediction endpoints.

Ports frontend/api/predict.py and frontend/api/dashboard-predict.py from
Vercel's raw BaseHTTPRequestHandler runtime to AWS Lambda behind API Gateway
(HTTP API, payload format 2.0).

Not using Mangum: Mangum adapts ASGI apps (FastAPI/Starlette), and these
handlers were never ASGI -- they're bare stdlib HTTP handlers. A direct
API Gateway proxy-integration handler (event dict in, response dict out) is
both simpler and a closer port of what actually exists.

Shares the exact same prediction logic (_lib/predict_core.run_predictions)
as the Vercel deployment -- copied in at build time by deploy.sh from
frontend/api/_lib -- so both platforms should return identical predictions
for the same inputs at the same moment.
"""
from __future__ import annotations

import json

from _lib.auth import check_api_key
from _lib.predict_core import run_predictions

CACHE_CONTROL = "public, max-age=1800, stale-while-revalidate=3600"


def _response(status: int, payload: dict, cache_control: str | None = None) -> dict:
    headers = {"Content-Type": "application/json"}
    if cache_control:
        headers["Cache-Control"] = cache_control
    return {"statusCode": status, "headers": headers, "body": json.dumps(payload)}


def predict(event, context):
    """Key-gated handler -- mirrors frontend/api/predict.py.

    Route: GET /predict, requires x-api-key header matching API_SECRET.
    """
    headers = event.get("headers") or {}  # API Gateway v2 lowercases header names
    if not check_api_key(headers):
        return _response(401, {"error": "Unauthorized. Provide a valid x-api-key header."})
    try:
        return _response(200, run_predictions(), cache_control=CACHE_CONTROL)
    except Exception as e:  # noqa: BLE001
        return _response(500, {"error": str(e)})


def dashboard_predict(event, context):
    """No-auth handler -- mirrors frontend/api/dashboard-predict.py.

    Route: GET /dashboard-predict. Same trust model as the Vercel version:
    intended to be called by this project's own frontend, not the public.
    """
    try:
        return _response(200, run_predictions(), cache_control=CACHE_CONTROL)
    except Exception as e:  # noqa: BLE001
        return _response(500, {"error": str(e)})
