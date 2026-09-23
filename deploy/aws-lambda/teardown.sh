#!/usr/bin/env bash
# Deletes everything deploy.sh created: the HTTP API, both Lambda
# functions, the ECR repository (and its images), and the IAM execution
# role. Leaves the AWS Budget in place (billing alerts are cheap
# insurance and harmless to keep) -- delete it yourself if you want:
#   aws budgets delete-budget --account-id <id> --budget-name stock-predictor-lambda-guard
set -euo pipefail

AWS_REGION="${AWS_REGION:-us-east-1}"
FUNCTION_PREFIX="${FUNCTION_PREFIX:-stock-predictor}"
ECR_REPO="${ECR_REPO:-$FUNCTION_PREFIX}"
API_NAME="${API_NAME:-$FUNCTION_PREFIX-api}"

API_ID="$(aws apigatewayv2 get-apis --region "$AWS_REGION" --query "Items[?Name=='$API_NAME'].ApiId" --output text)"
if [ -n "$API_ID" ] && [ "$API_ID" != "None" ]; then
  aws apigatewayv2 delete-api --api-id "$API_ID" --region "$AWS_REGION"
  echo "deleted API $API_ID"
fi

aws lambda delete-function --function-name "$FUNCTION_PREFIX-predict" --region "$AWS_REGION" 2>/dev/null \
  && echo "deleted function $FUNCTION_PREFIX-predict" || true
aws lambda delete-function --function-name "$FUNCTION_PREFIX-dashboard-predict" --region "$AWS_REGION" 2>/dev/null \
  && echo "deleted function $FUNCTION_PREFIX-dashboard-predict" || true

aws ecr delete-repository --repository-name "$ECR_REPO" --force --region "$AWS_REGION" 2>/dev/null \
  && echo "deleted ECR repo $ECR_REPO" || true

ROLE_NAME="$FUNCTION_PREFIX-exec-role"
aws iam detach-role-policy --role-name "$ROLE_NAME" \
  --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole 2>/dev/null || true
aws iam delete-role --role-name "$ROLE_NAME" 2>/dev/null && echo "deleted IAM role $ROLE_NAME" || true

echo "Torn down. Budget alert (if any) left in place -- see script header to remove it too."
