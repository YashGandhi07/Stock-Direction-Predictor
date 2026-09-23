#!/usr/bin/env bash
# Runs the built image locally via the Lambda Runtime Interface Emulator
# (baked into public.ecr.aws/lambda/python images) and invokes one handler
# through it, so you can sanity-check the image before pushing anything to
# AWS. Build first: docker build --platform linux/amd64 -t stock-predictor:latest .
# (deploy.sh does this staging + build for you if you'd rather just run that).
#
# Usage:
#   ./local-test.sh predict            # GET /predict, no key -> expect 401
#   ./local-test.sh predict test-key   # GET /predict, x-api-key: test-key
#   ./local-test.sh dashboard_predict  # GET /dashboard-predict, no auth
set -euo pipefail

HANDLER="${1:?Usage: ./local-test.sh <predict|dashboard_predict> [api-key]}"
API_KEY="${2:-}"
IMAGE="${IMAGE:-stock-predictor:latest}"
CONTAINER_NAME="stock-predictor-local-test"

docker rm -f "$CONTAINER_NAME" >/dev/null 2>&1 || true
docker run --rm -d --name "$CONTAINER_NAME" -p 9000:8080 \
  -e API_SECRET="test-key" \
  "$IMAGE" "handler.$HANDLER" >/dev/null
trap 'docker rm -f "$CONTAINER_NAME" >/dev/null 2>&1 || true' EXIT

echo "waiting for container to be ready..."
sleep 2

HEADERS="{}"
if [ -n "$API_KEY" ]; then
  HEADERS="{\"x-api-key\":\"$API_KEY\"}"
fi

curl -s -XPOST "http://localhost:9000/2015-03-31/functions/function/invocations" \
  -d "{\"headers\":$HEADERS,\"requestContext\":{\"http\":{\"method\":\"GET\"}}}" \
  | python3 -m json.tool
