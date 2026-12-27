#!/usr/bin/env python3
"""Compare AWS Lambda predictions against the live Vercel deployment.

Both endpoints run the exact same _lib/predict_core.run_predictions() logic
(the Lambda image is built by copying frontend/api/_lib verbatim), so calls
made close together should match exactly. run_predictions() pulls live
market data via yfinance, so a mismatch on calls made minutes apart -- e.g.
straddling a data refresh -- isn't necessarily a bug; rerun both close
together before treating a mismatch as a real discrepancy.

Usage:
    python3 compare_endpoints.py https://xxxx.execute-api.us-east-1.amazonaws.com
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request

VERCEL_BASE = "https://frontend-gamma-black-89.vercel.app/api"


def fetch(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=60) as resp:
        return json.loads(resp.read())


def index_by(preds: list[dict]) -> dict:
    return {(p["ticker"], p["horizon"]): p for p in preds}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("aws_base_url", help="API Gateway base URL, e.g. https://xxxx.execute-api.us-east-1.amazonaws.com")
    args = ap.parse_args()
    aws_base = args.aws_base_url.rstrip("/")

    print("Fetching Vercel /api/dashboard-predict ...")
    vercel = fetch(f"{VERCEL_BASE}/dashboard-predict")
    print("Fetching AWS /dashboard-predict ...")
    aws = fetch(f"{aws_base}/dashboard-predict")

    v = index_by(vercel["predictions"])
    a = index_by(aws["predictions"])

    mismatches = 0
    for key in sorted(set(v) | set(a)):
        vp, ap_ = v.get(key), a.get(key)
        if vp is None or ap_ is None:
            print(f"MISSING  {key}: vercel={'yes' if vp else 'no'} aws={'yes' if ap_ else 'no'}")
            mismatches += 1
            continue
        if vp["direction"] != ap_["direction"] or abs(vp["confidence"] - ap_["confidence"]) > 1e-6:
            print(f"MISMATCH {key}: vercel={vp['direction']}/{vp['confidence']} aws={ap_['direction']}/{ap_['confidence']}")
            mismatches += 1
        else:
            print(f"match    {key}: {vp['direction']}/{vp['confidence']}")

    total = len(set(v) | set(a))
    print(f"\n{total - mismatches}/{total} matched.")
    sys.exit(1 if mismatches else 0)


if __name__ == "__main__":
    main()
