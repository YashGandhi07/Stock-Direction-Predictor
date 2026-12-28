"""Key-gated public API: serve real trained-model predictions for all
tracked tickers.

This is the endpoint external/programmatic API consumers use. It requires
an `x-api-key` header matching the API_SECRET env var. The dashboard itself
does NOT call this directly — see api/dashboard-predict.py, which runs the
same underlying logic server-side without exposing a key to the browser.

This endpoint NEVER trains — it only loads the model artifacts produced by
backend/ml/training/train.py (copied into api/_lib/models/) and scores the
latest available feature row. If a ticker/horizon combo has no artifact, it
is simply omitted from the response rather than guessed at.
"""
from __future__ import annotations

import os
import sys
from http.server import BaseHTTPRequestHandler

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "_lib"))  # for unpickling backend.ml.models.registry

from _lib.auth import check_api_key
from _lib.json_response import send_json
from _lib.predict_core import run_predictions

CACHE_CONTROL = "public, max-age=1800, stale-while-revalidate=3600"


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if not check_api_key(self.headers):
            send_json(self, 401, {"error": "Unauthorized. Provide a valid x-api-key header."})
            return

        try:
            send_json(self, 200, run_predictions(), cache_control=CACHE_CONTROL)
        except Exception as e:  # noqa: BLE001
            print(f"predict failed: {e}")
            send_json(self, 500, {"error": "Internal error"})
