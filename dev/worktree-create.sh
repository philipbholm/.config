#!/bin/bash
set -euo pipefail

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
. "$SCRIPT_DIR/lib/cli.sh"
dev_help_if_requested worktree-create "$@"
. "$SCRIPT_DIR/lib/checkout.sh"

prepare=true
if [[ "${1:-}" == --no-prepare ]]; then
  prepare=false
  shift
fi

if [[ $# -lt 2 || $# -gt 3 ]]; then
  dev_help worktree-create >&2
  exit 1
fi

name=$1
branch=$2
start_point=${3:-}
[[ "$branch" != -* && "$start_point" != -* ]] ||
  dev_cli_error "branch and start-point must not begin with a dash"

if [[ ! "$name" =~ ^[a-zA-Z0-9][a-zA-Z0-9._-]*$ ]]; then
  echo "Error: name must contain only letters, numbers, dots, underscores, and hyphens." >&2
  exit 1
fi

current_root=$(git rev-parse --show-toplevel 2>/dev/null) || {
  echo "Error: not inside a git repository" >&2
  exit 1
}
common_dir=$(dev_git_common_dir_abs "$current_root") || {
  echo "Error: could not resolve the git common dir" >&2
  exit 1
}
main_repo=$(dirname "$common_dir")
worktree_base=$(dev_worktree_base_for_repo "$main_repo")
worktree_path="$worktree_base/$name"

if [[ -e "$worktree_path" ]]; then
  echo "Error: $worktree_path already exists." >&2
  exit 1
fi

mkdir -p "$worktree_base"

base=HEAD
if git -C "$main_repo" remote get-url origin >/dev/null 2>&1; then
  git -C "$main_repo" fetch --quiet origin ||
    echo "Warning: git fetch origin failed; using the last fetched origin branches." >&2
  base=$(git -C "$main_repo" symbolic-ref --quiet --short refs/remotes/origin/HEAD 2>/dev/null) || base=origin/master
fi

if git -C "$main_repo" show-ref --verify --quiet "refs/heads/$branch"; then
  if [[ -n "$start_point" ]]; then
    echo "Error: branch '$branch' already exists; do not pass a start point." >&2
    exit 1
  fi
  git -C "$main_repo" worktree add "$worktree_path" "$branch"
elif git -C "$main_repo" show-ref --verify --quiet "refs/remotes/origin/$branch"; then
  if [[ -n "$start_point" ]]; then
    echo "Error: origin/$branch already exists; do not pass a start point." >&2
    exit 1
  fi
  git -C "$main_repo" worktree add --track -b "$branch" "$worktree_path" "origin/$branch"
else
  git -C "$main_repo" worktree add --no-track -b "$branch" "$worktree_path" "${start_point:-$base}"
fi

prepared=false
if [[ "$main_repo" == "${DEV_MAIN_REPO:-$HOME/work/ledidi-monorepo}" ]]; then
  (cd "$worktree_path" && bash "$SCRIPT_DIR/context-render.sh") ||
    echo "Warning: context sync failed; AGENTS.md may be missing." >&2
  if [[ "$prepare" == true ]]; then
    (cd "$worktree_path" && bash "$SCRIPT_DIR/stack.sh" prepare) || {
      echo >&2
      echo "Created $worktree_path on branch $branch, but preparing it for tests failed." >&2
      echo "Fix the error above, then run dev stack prepare in that directory." >&2
      exit 1
    }
    prepared=true
  fi
fi

echo
echo "Created $worktree_path on branch $branch."
if [[ "$prepared" == true ]]; then
  echo "Dependencies, generated code and the test database are ready. Run dev stack up for the browser."
fi
echo "Continue in that directory."
