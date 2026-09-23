#!/usr/bin/env bash
# Builds the Lambda container image and deploys/updates:
#   - an ECR repository holding it
#   - two Lambda functions (predict, dashboard-predict) sharing that image
#   - an IAM execution role scoped to just CloudWatch Logs
#   - an HTTP API (API Gateway v2) routing GET /predict and
#     GET /dashboard-predict to them
#
# Safe to re-run: functions/routes/integrations are created only if missing,
# and update-function-code is used when they already exist.
#
# Requires: aws CLI configured (aws configure / SSO), Docker running.
# Optional env vars: AWS_REGION (default us-east-1), FUNCTION_PREFIX
# (default stock-predictor), API_SECRET (sets the predict endpoint's key --
# without it the function deploys with no API_SECRET set, so predict.py's
# check_api_key fails closed and every request 401s until you set one).
set -euo pipefail

AWS_REGION="${AWS_REGION:-us-east-1}"
FUNCTION_PREFIX="${FUNCTION_PREFIX:-stock-predictor}"
ECR_REPO="${ECR_REPO:-$FUNCTION_PREFIX}"
API_NAME="${API_NAME:-$FUNCTION_PREFIX-api}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

echo "== 1/6: staging shared code + models from frontend/api/_lib =="
rm -rf "$SCRIPT_DIR/_lib" "$SCRIPT_DIR/backend"
mkdir -p "$SCRIPT_DIR/_lib/models"
cp "$REPO_ROOT/frontend/api/_lib/__init__.py" \
   "$REPO_ROOT/frontend/api/_lib/auth.py" \
   "$REPO_ROOT/frontend/api/_lib/predict_core.py" \
   "$REPO_ROOT/frontend/api/_lib/ml_features.py" \
   "$REPO_ROOT/frontend/api/_lib/explain.py" \
   "$SCRIPT_DIR/_lib/"
cp "$REPO_ROOT"/frontend/api/_lib/models/*.joblib "$REPO_ROOT"/frontend/api/_lib/models/*.meta.json "$SCRIPT_DIR/_lib/models/"
mkdir -p "$SCRIPT_DIR/backend/ml/models"
cp "$REPO_ROOT/frontend/api/_lib/backend/__init__.py" "$SCRIPT_DIR/backend/"
cp "$REPO_ROOT/frontend/api/_lib/backend/ml/__init__.py" "$SCRIPT_DIR/backend/ml/"
cp "$REPO_ROOT/frontend/api/_lib/backend/ml/models/__init__.py" \
   "$REPO_ROOT/frontend/api/_lib/backend/ml/models/registry.py" \
   "$SCRIPT_DIR/backend/ml/models/"

echo "== 2/6: ECR login + repo =="
ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"
ECR_URI="$ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/$ECR_REPO"
aws ecr describe-repositories --repository-names "$ECR_REPO" --region "$AWS_REGION" >/dev/null 2>&1 \
  || aws ecr create-repository --repository-name "$ECR_REPO" --region "$AWS_REGION" >/dev/null
aws ecr get-login-password --region "$AWS_REGION" \
  | docker login --username AWS --password-stdin "$ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com"

echo "== 3/6: build + push image =="
# --provenance=false --sbom=false: modern buildx attaches attestations by
# default, producing an OCI manifest list Lambda's CreateFunction rejects
# ("image manifest, config or layer media type ... is not supported").
docker build --platform linux/amd64 --provenance=false --sbom=false -t "$ECR_REPO:latest" "$SCRIPT_DIR"
docker tag "$ECR_REPO:latest" "$ECR_URI:latest"
docker push "$ECR_URI:latest"

echo "== 4/6: IAM execution role =="
ROLE_NAME="$FUNCTION_PREFIX-exec-role"
if ! aws iam get-role --role-name "$ROLE_NAME" >/dev/null 2>&1; then
  aws iam create-role --role-name "$ROLE_NAME" \
    --assume-role-policy-document '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"lambda.amazonaws.com"},"Action":"sts:AssumeRole"}]}' >/dev/null
  aws iam attach-role-policy --role-name "$ROLE_NAME" \
    --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
  echo "   waiting for IAM role to propagate..."
  sleep 10
fi
ROLE_ARN="arn:aws:iam::$ACCOUNT_ID:role/$ROLE_NAME"

echo "== 5/6: Lambda functions =="
# memory-size 2048 (not the 512/1024 default): Lambda's fixed ~10s INIT-phase
# timeout was getting hit importing numpy/pandas/scikit-learn on a cold start
# at 1024MB -- Lambda scales CPU with memory, so 1024MB wasn't fast enough
# and the retried init pushed total latency past API Gateway's 30s hard
# integration timeout (503 to the caller). 2048MB clears INIT well under 10s.
create_or_update_fn () {
  local fn_name="$1" cmd="$2"
  if aws lambda get-function --function-name "$fn_name" --region "$AWS_REGION" >/dev/null 2>&1; then
    aws lambda update-function-code --function-name "$fn_name" --image-uri "$ECR_URI:latest" --region "$AWS_REGION" >/dev/null
    aws lambda wait function-updated --function-name "$fn_name" --region "$AWS_REGION"
  else
    aws lambda create-function --function-name "$fn_name" \
      --package-type Image --code ImageUri="$ECR_URI:latest" \
      --role "$ROLE_ARN" --timeout 60 --memory-size 2048 \
      --image-config "Command=$cmd" \
      --region "$AWS_REGION" >/dev/null
    aws lambda wait function-active --function-name "$fn_name" --region "$AWS_REGION"
  fi
}
create_or_update_fn "$FUNCTION_PREFIX-predict" '["handler.predict"]'
create_or_update_fn "$FUNCTION_PREFIX-dashboard-predict" '["handler.dashboard_predict"]'

if [ -n "${API_SECRET:-}" ]; then
  aws lambda update-function-configuration --function-name "$FUNCTION_PREFIX-predict" \
    --environment "Variables={API_SECRET=$API_SECRET}" --region "$AWS_REGION" >/dev/null
  aws lambda wait function-updated --function-name "$FUNCTION_PREFIX-predict" --region "$AWS_REGION"
else
  echo "   NOTE: API_SECRET not set -- $FUNCTION_PREFIX-predict will 401 every request until you set one"
  echo "   (rerun with API_SECRET=... or: aws lambda update-function-configuration --function-name $FUNCTION_PREFIX-predict --environment 'Variables={API_SECRET=...}')"
fi

echo "== 6/6: HTTP API Gateway =="
API_ID="$(aws apigatewayv2 get-apis --region "$AWS_REGION" --query "Items[?Name=='$API_NAME'].ApiId" --output text)"
if [ -z "$API_ID" ] || [ "$API_ID" = "None" ]; then
  API_ID="$(aws apigatewayv2 create-api --name "$API_NAME" --protocol-type HTTP --region "$AWS_REGION" --query ApiId --output text)"
  aws apigatewayv2 create-stage --api-id "$API_ID" --stage-name '$default' --auto-deploy --region "$AWS_REGION" >/dev/null
fi

wire_route () {
  local fn_name="$1" route_key="$2"
  local fn_arn integ_id route_id
  fn_arn="$(aws lambda get-function --function-name "$fn_name" --region "$AWS_REGION" --query 'Configuration.FunctionArn' --output text)"

  integ_id="$(aws apigatewayv2 get-integrations --api-id "$API_ID" --region "$AWS_REGION" \
    --query "Items[?IntegrationUri=='$fn_arn'].IntegrationId" --output text)"
  if [ -z "$integ_id" ] || [ "$integ_id" = "None" ]; then
    integ_id="$(aws apigatewayv2 create-integration --api-id "$API_ID" --integration-type AWS_PROXY \
      --integration-uri "$fn_arn" --payload-format-version 2.0 --region "$AWS_REGION" --query IntegrationId --output text)"
  fi

  route_id="$(aws apigatewayv2 get-routes --api-id "$API_ID" --region "$AWS_REGION" \
    --query "Items[?RouteKey=='$route_key'].RouteId" --output text)"
  if [ -z "$route_id" ] || [ "$route_id" = "None" ]; then
    aws apigatewayv2 create-route --api-id "$API_ID" --route-key "$route_key" \
      --target "integrations/$integ_id" --region "$AWS_REGION" >/dev/null
  fi

  aws lambda add-permission --function-name "$fn_name" \
    --statement-id "apigw-invoke-$(echo "$route_key" | tr -c 'a-zA-Z0-9' '-')" \
    --action lambda:InvokeFunction --principal apigateway.amazonaws.com \
    --source-arn "arn:aws:execute-api:$AWS_REGION:$ACCOUNT_ID:$API_ID/*/*" \
    --region "$AWS_REGION" >/dev/null 2>&1 || true
}
wire_route "$FUNCTION_PREFIX-predict" "GET /predict"
wire_route "$FUNCTION_PREFIX-dashboard-predict" "GET /dashboard-predict"

ENDPOINT="$(aws apigatewayv2 get-api --api-id "$API_ID" --region "$AWS_REGION" --query ApiEndpoint --output text)"
echo
echo "Deployed. Base URL: $ENDPOINT"
echo "  GET $ENDPOINT/predict            (needs x-api-key header)"
echo "  GET $ENDPOINT/dashboard-predict"
