#!/bin/bash
set -euo pipefail

script_path=${BASH_SOURCE[0]}
while [[ -L "$script_path" ]]; do
  script_parent=$(cd "$(dirname "$script_path")" && pwd)
  script_path=$(readlink "$script_path")
  [[ "$script_path" == /* ]] || script_path="$script_parent/$script_path"
done
SCRIPT_DIR=$(cd "$(dirname "$script_path")" && pwd)
. "$SCRIPT_DIR/lib/cli.sh"
dev_help_if_requested legacy "$@"

action=${1:-}
[[ -n "$action" ]] || { dev_help legacy; exit 0; }
shift

. "$SCRIPT_DIR/legacy/env.sh"

LOGS="$LEGACY_STATE/logs"
PIDS="$LEGACY_STATE/pids"
PYTHON="$LEGACY_VENV/bin/python"
SERVICES=(moto shim cde stats async_import worker frontend)
mkdir -p "$LOGS" "$PIDS"

port_of() {
  case "$1" in
    moto) echo "$MOTO_PORT" ;;
    shim) echo "$SHIM_PORT" ;;
    cde) echo "$CDE_PORT" ;;
    stats) echo "$STATS_PORT" ;;
    async_import) echo "$ASYNC_IMPORT_PORT" ;;
    frontend) echo "$FRONTEND_PORT" ;;
    *) echo "" ;;
  esac
}

is_running() {
  [[ -f "$PIDS/$1.pid" ]] && kill -0 "$(<"$PIDS/$1.pid")" 2>/dev/null
}

start_service() {
  local name=$1 directory=$2
  shift 2
  if is_running "$name"; then
    echo "$name already running"
    return
  fi
  local port
  port=$(port_of "$name")
  if [[ -n "$port" ]] && lsof -ti "tcp:$port" -sTCP:LISTEN >/dev/null 2>&1; then
    echo "Error: port $port is taken, so $name cannot start. Another checkout's legacy stack may be running; run dev legacy down there." >&2
    exit 1
  fi
  (cd "$directory" && exec nohup "$@" >"$LOGS/$name.log" 2>&1 </dev/null) &
  echo $! >"$PIDS/$name.pid"
  echo "started $name"
}

stop_service() {
  local name=$1 port pid
  [[ -f "$PIDS/$name.pid" ]] || return 0
  pid=$(<"$PIDS/$name.pid")
  pkill -P "$pid" 2>/dev/null || true
  kill "$pid" 2>/dev/null || true
  for _ in $(seq 1 20); do
    kill -0 "$pid" 2>/dev/null || break
    sleep 0.5
  done
  port=$(port_of "$name")
  if [[ -n "$port" ]]; then
    lsof -ti "tcp:$port" -sTCP:LISTEN 2>/dev/null | xargs kill 2>/dev/null || true
  fi
  rm -f "$PIDS/$name.pid"
  echo "stopped $name"
}

wait_for_port() {
  local name=$1 port attempts=${2:-120}
  port=$(port_of "$name")
  for _ in $(seq 1 "$attempts"); do
    nc -z localhost "$port" 2>/dev/null && return 0
    is_running "$name" || break
    sleep 1
  done
  echo "Error: $name did not open port $port. See $LOGS/$name.log" >&2
  exit 1
}

frontend_node_path() {
  local version
  version=$(ls "$HOME/.nvm/versions/node" 2>/dev/null | grep '^v24\.' | sort -V | tail -n 1 || true)
  if [[ -n "$version" ]]; then
    printf '%s\n' "$HOME/.nvm/versions/node/$version/bin:$PATH"
  else
    printf '%s\n' "$PATH"
  fi
}

setup_python() {
  local requirements="$PY_ROOT/third_party/python/requirements.txt" stamp="$LEGACY_VENV/.requirements-hash" hash
  hash=$(shasum -a 256 "$requirements" | cut -d' ' -f1)
  if [[ ! -x "$PYTHON" || ! -f "$stamp" || "$(<"$stamp")" != "$hash" ]]; then
    command -v uv >/dev/null || { echo "Error: uv is missing. Run: brew install uv" >&2; exit 1; }
    echo "Installing legacy Python dependencies into $LEGACY_VENV"
    [[ -x "$PYTHON" ]] || uv venv --python 3.11 "$LEGACY_VENV" >"$LOGS/python-install.log" 2>&1
    VIRTUAL_ENV="$LEGACY_VENV" uv pip install -r "$requirements" 'grpcio-tools<1.72' 'moto[server]' \
      >>"$LOGS/python-install.log" 2>&1 || {
      echo "Error: Python install failed. See $LOGS/python-install.log" >&2
      exit 1
    }
    echo "$hash" >"$stamp"
  fi

  local client="$PY_ROOT/src/python/libs/common/service_clients/codelist_client"
  if [[ ! -f "$client/codelist_pb2.py" || "$client/codelist.proto" -nt "$client/codelist_pb2.py" ]]; then
    echo "Generating the codelist gRPC client"
    (cd "$PY_ROOT" && "$PYTHON" -m grpc_tools.protoc -I src/python --python_out=src/python \
      --grpc_python_out=src/python src/python/libs/common/service_clients/codelist_client/codelist.proto)
  fi
}

setup_frontend() {
  export PATH
  PATH=$(frontend_node_path)
  if [[ ! -d "$FRONTEND_DIR/node_modules" ]]; then
    echo "Installing legacy frontend dependencies"
    (cd "$FRONTEND_DIR" && npx --yes yarn@1.22.22 install --frozen-lockfile >"$LOGS/frontend-install.log" 2>&1) || {
      echo "Error: frontend install failed. See $LOGS/frontend-install.log" >&2
      exit 1
    }
  fi
  (cd "$FRONTEND_DIR" && npx tsx react-svgr.ts && node scripts/getCommitHash.js) >"$LOGS/frontend-generate.log" 2>&1
  cp "$LEGACY_TOOLS/frontend/frontend.env" "$FRONTEND_DIR/.envs/.env.offline"
}

exclude_generated_files() {
  local exclude path
  exclude="$(git -C "$WORKTREE" rev-parse --git-common-dir)/info/exclude"
  mkdir -p "$(dirname "$exclude")"
  touch "$exclude"
  for path in \
    apps/legacy-frontend/.envs/.env.offline \
    legacy/ledidi-python/src/python/libs/common/service_clients/codelist_client/codelist_pb2.py \
    legacy/ledidi-python/src/python/libs/common/service_clients/codelist_client/codelist_pb2_grpc.py; do
    grep -qxF "$path" "$exclude" || echo "$path" >>"$exclude"
  done
}

setup() {
  exclude_generated_files
  setup_python
  setup_frontend
}

start_infrastructure() {
  (cd "$WORKTREE" && bash "$SCRIPT_DIR/dev.sh" stack up codelist) || {
    echo "Error: dev stack up codelist failed, so no legacy service started. Its error is printed above the codelist log." >&2
    exit 1
  }
  . "$SCRIPT_DIR/legacy/env.sh"
  start_service moto "$PY_ROOT" "$LEGACY_VENV/bin/moto_server" -p "$MOTO_PORT"
  wait_for_port moto
  "$PYTHON" "$LEGACY_TOOLS/seed_moto.py"
  psql -h localhost -U postgres -Atc "select 1 from pg_database where datname='$LEGACY_DB'" | grep -q 1 ||
    psql -h localhost -U postgres -qc "create database $LEGACY_DB"
  psql -h localhost -U postgres -d "$LEGACY_DB" -q -f "$LEGACY_TOOLS/schema.sql" 2>&1 | grep -v 'already exists' || true
  start_service shim "$PY_ROOT" "$PYTHON" "$LEGACY_TOOLS/shim.py"
  wait_for_port shim
}

start_backend() {
  start_service cde "$PY_ROOT" "$PYTHON" "$LEGACY_TOOLS/run_py.py" services.create_data_entry.main
  start_service stats "$PY_ROOT" "$PYTHON" "$LEGACY_TOOLS/run_py.py" services.stats.main
  start_service async_import "$PY_ROOT" "$PYTHON" "$LEGACY_TOOLS/run_py.py" async_import
  start_service worker "$PY_ROOT" "$PYTHON" "$LEGACY_TOOLS/run_py.py" services.async_service.sqs_wrapper
  wait_for_port cde
  wait_for_port stats
  wait_for_port async_import
}

start_frontend() {
  PATH=$(frontend_node_path) NODE_OPTIONS=--max-old-space-size=8192 \
    start_service frontend "$FRONTEND_DIR" npx webpack serve --mode=development \
    --config "$LEGACY_TOOLS/frontend/webpack.offline.js" --env ENV=offline
  echo "Waiting for the frontend build"
  wait_for_port frontend 300
}

print_summary() {
  cat <<SUMMARY

Legacy stack for $STACK_NAME is running.
  Open        http://localhost:$FRONTEND_PORT/offline-shell?path=/projects
  CDE         http://localhost:$CDE_PORT/sync_async
  Stats       http://localhost:$STATS_PORT/sync_async
  Import      http://localhost:$ASYNC_IMPORT_PORT/api/v1/
  Fake Java   http://localhost:$SHIM_PORT
  moto        http://localhost:$MOTO_PORT
  Codelist    $CODELIST_GRPC
  Database    $LEGACY_DB on localhost:5432
  Logs        $LOGS
SUMMARY
}

case "$action" in
  setup) setup ;;
  up)
    setup
    start_infrastructure
    start_backend
    start_frontend
    print_summary
    ;;
  down)
    for ((index = ${#SERVICES[@]} - 1; index >= 0; index--)); do stop_service "${SERVICES[index]}"; done
    echo "The codelist service belongs to dev stack; stop it with dev stack down."
    ;;
  restart)
    [[ $# -gt 0 ]] || dev_cli_error "dev legacy restart needs service names"
    for name in "$@"; do stop_service "$name"; done
    sleep 1
    start_infrastructure
    start_backend
    [[ " $* " != *" frontend "* ]] || start_frontend
    ;;
  ps)
    for name in "${SERVICES[@]}"; do
      if is_running "$name"; then echo "$name running"; else echo "$name stopped"; fi
    done
    ;;
  logs)
    [[ $# -eq 1 ]] || dev_cli_error "dev legacy logs needs one service name"
    tail -n "${LINES:-80}" "$LOGS/$1.log"
    ;;
  python) exec "$PYTHON" "$@" ;;
  psql) exec psql -h localhost -U postgres -d "$LEGACY_DB" "$@" ;;
  destroy)
    for ((index = ${#SERVICES[@]} - 1; index >= 0; index--)); do stop_service "${SERVICES[index]}"; done
    psql -h localhost -U postgres -qc "drop database if exists $LEGACY_DB with (force)"
    rm -rf "$LEGACY_STATE"
    echo "Dropped $LEGACY_DB and removed $LEGACY_STATE"
    ;;
  *) dev_cli_error "unknown command: legacy $action" ;;
esac
