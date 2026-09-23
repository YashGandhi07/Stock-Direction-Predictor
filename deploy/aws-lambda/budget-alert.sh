#!/usr/bin/env bash
# Sets up an AWS Budget with email alerts, BEFORE anything else in this
# folder gets deployed -- run this first.
#
# Uses AWS Budgets' built-in EMAIL subscriber type, so no SNS topic setup
# is needed. Requires budgets:ModifyBudget (or an admin-equivalent policy)
# on the credentials aws CLI is configured with.
#
# Usage:
#   ALERT_EMAIL=you@example.com ./budget-alert.sh
#   ALERT_EMAIL=you@example.com BUDGET_LIMIT_USD=3 ./budget-alert.sh
set -euo pipefail

: "${ALERT_EMAIL:?Set ALERT_EMAIL to the address that should receive billing alerts, e.g. ALERT_EMAIL=you@example.com ./budget-alert.sh}"
BUDGET_LIMIT_USD="${BUDGET_LIMIT_USD:-5}"
BUDGET_NAME="${BUDGET_NAME:-stock-predictor-lambda-guard}"

ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

cat > "$TMP_DIR/budget.json" <<JSON
{
  "BudgetName": "$BUDGET_NAME",
  "BudgetLimit": {"Amount": "$BUDGET_LIMIT_USD", "Unit": "USD"},
  "TimeUnit": "MONTHLY",
  "BudgetType": "COST"
}
JSON

cat > "$TMP_DIR/notifications.json" <<JSON
[
  {
    "Notification": {"NotificationType": "ACTUAL", "ComparisonOperator": "GREATER_THAN", "Threshold": 50, "ThresholdType": "PERCENTAGE"},
    "Subscribers": [{"SubscriptionType": "EMAIL", "Address": "$ALERT_EMAIL"}]
  },
  {
    "Notification": {"NotificationType": "ACTUAL", "ComparisonOperator": "GREATER_THAN", "Threshold": 100, "ThresholdType": "PERCENTAGE"},
    "Subscribers": [{"SubscriptionType": "EMAIL", "Address": "$ALERT_EMAIL"}]
  },
  {
    "Notification": {"NotificationType": "FORECASTED", "ComparisonOperator": "GREATER_THAN", "Threshold": 100, "ThresholdType": "PERCENTAGE"},
    "Subscribers": [{"SubscriptionType": "EMAIL", "Address": "$ALERT_EMAIL"}]
  }
]
JSON

aws budgets create-budget --account-id "$ACCOUNT_ID" \
  --budget "file://$TMP_DIR/budget.json" \
  --notifications-with-subscribers "file://$TMP_DIR/notifications.json"

echo "Budget '$BUDGET_NAME' created: \$$BUDGET_LIMIT_USD/month, alerts to $ALERT_EMAIL"
echo "  at 50% actual spend, 100% actual spend, and 100% forecasted spend."
echo "AWS will send a confirmation-style email to $ALERT_EMAIL the first time a notification fires -- that's normal."
