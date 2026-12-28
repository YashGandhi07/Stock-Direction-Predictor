"""Browser-facing proxy for predictions.

Called directly by the public dashboard (app.js) with no credentials — the
API key never needs to reach the visitor's browser because this function
runs server-side and calls the shared prediction logic in-process (not over
HTTP), so there's no key to attach in the first place. Same-origin only:
intended to be called from this site's own frontend, not as a public API.
See api/predict.py for the key-gated version meant for external consumers.
"""
from __future__ import annotations

import os
import sys
from http.server import BaseHTTPRequestHandler

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "_lib"))  # for unpickling backend.ml.models.registry

from _lib.json_response import send_json
from _lib.predict_core import run_predictions

CACHE_CONTROL = "public, max-age=1800, stale-while-revalidate=3600"


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            send_json(self, 200, run_predictions(), cache_control=CACHE_CONTROL)
        except Exception as e:  # noqa: BLE001
            print(f"predict failed: {e}")
            send_json(self, 500, {"error": "Internal error"})
