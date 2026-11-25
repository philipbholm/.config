#!/bin/bash

LEGACY_TOOLS=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
export LEGACY_TOOLS

WORKTREE=$(git rev-parse --show-toplevel 2>/dev/null) || {
  echo "Error: run dev legacy inside a Ledidi monorepo checkout." >&2
  exit 2
}
[[ -d "$WORKTREE/legacy/ledidi-python" ]] || {
  echo "Error: $WORKTREE has no legacy/ledidi-python. Fetch and use a checkout based on a recent origin/master." >&2
  exit 2
}
export WORKTREE
STACK_NAME=$(basename "$WORKTREE")
STACKS_DIR=${DEV_STACKS_DIR:-$HOME/work/.dev-stacks}
export LEGACY_STATE="$STACKS_DIR/$STACK_NAME/legacy"
export LEGACY_VENV="$STACKS_DIR/.legacy-venv"
export PY_ROOT="$WORKTREE/legacy/ledidi-python"
export FRONTEND_DIR="$WORKTREE/apps/legacy-frontend"
export PYTHONPATH="$PY_ROOT/src/python:$LEGACY_TOOLS:$LEGACY_TOOLS/harness"

slot=0
[[ -r "$STACKS_DIR/$STACK_NAME/worktree-slot" ]] && slot=$(<"$STACKS_DIR/$STACK_NAME/worktree-slot")

export MOTO_PORT=5600
export SHIM_PORT=5601
export CDE_PORT=6969
export STATS_PORT=6970
export ASYNC_IMPORT_PORT=6971
export FRONTEND_PORT=3000
export CODELIST_GRPC="localhost:$((50005 + slot * 100))"
export LEGACY_DB="legacy_core_${STACK_NAME//-/_}"

export AWS_ACCESS_KEY_ID=offline
export AWS_SECRET_ACCESS_KEY=offline
export AWS_DEFAULT_REGION=eu-central-1
export AWS_REGION=eu-central-1
export AWS_ENDPOINT_URL="http://localhost:$MOTO_PORT"
export AWS_ENDPOINT_URL_LAMBDA="http://localhost:$SHIM_PORT"
export AWS_EC2_METADATA_DISABLED=true
unset AWS_PROFILE AWS_SESSION_TOKEN

export environment=test
export IS_LOCAL_TESTING_ENV=0
export EXT_DB=0
export DISABLE_DB_SSL=true
export SERVICE_LOGLEVEL=INFO
export CODELIST_COGNITO_CLIENT_ID=offline
export CODELIST_COGNITO_CLIENT_SECRET=offline
export CODELIST_COGNITO_DOMAIN=offline
export CODELIST_COGNITO_REGION=eu-central-1
export codelist_service_url="$CODELIST_GRPC"

export OFFLINE_ISSUER="http://localhost:$SHIM_PORT/cognito/eu-central-1/offline-pool"
export OFFLINE_CLIENT_ID=offlineclient
export OFFLINE_USERNAME=offline-user
export OFFLINE_USER_ID=1
