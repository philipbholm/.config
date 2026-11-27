#!/bin/bash
set -euo pipefail

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
. "$SCRIPT_DIR/lib/checkout.sh"

mode=apply
case "${1:-}" in
  --check) mode=check; shift ;;
  --unwatch) mode=unwatch; shift ;;
esac
(( $# > 0 )) || { echo "Usage: watchman-checkout.sh [--check|--unwatch] <checkout>..." >&2; exit 2; }

has_watchman() {
  command -v watchman >/dev/null 2>&1
}

is_watched() {
  watchman watch-list 2>/dev/null | python3 -I -c 'import json, sys; sys.exit(sys.argv[1] not in json.load(sys.stdin)["roots"])' "$1"
}

ignored_dirs() {
  local checkout=$1
  {
    if ! dev_is_worktree_repo "$checkout"; then
      printf '%s\n' .worktrees .claude/worktrees
    fi
    git -C "$checkout" ls-files -- 'package.json' '*/package.json' |
      sed -e 's#package\.json$#node_modules#'
  } | LC_ALL=C sort -u
}

desired_config() {
  local checkout=$1
  local dirs=()
  local dir
  while IFS= read -r dir; do
    dirs+=("    \"$dir\"")
  done < <(ignored_dirs "$checkout")
  printf '{\n  "ignore_dirs": [\n'
  local last=$(( ${#dirs[@]} - 1 ))
  local index
  for index in "${!dirs[@]}"; do
    if (( index < last )); then
      printf '%s,\n' "${dirs[$index]}"
    else
      printf '%s\n' "${dirs[$index]}"
    fi
  done
  printf '  ]\n}\n'
}

hide_from_git() {
  local checkout=$1
  local exclude_file
  exclude_file=$(git -C "$checkout" rev-parse --path-format=absolute --git-path info/exclude)
  if ! grep -qxF '/.watchmanconfig' "$exclude_file" 2>/dev/null; then
    mkdir -p "$(dirname "$exclude_file")"
    printf '/.watchmanconfig\n' >> "$exclude_file"
  fi
}

apply() {
  local checkout=$1
  local config="$checkout/.watchmanconfig"
  local desired changed=false
  desired=$(desired_config "$checkout")
  if [[ "$(cat "$config" 2>/dev/null)" != "$desired" ]]; then
    printf '%s\n' "$desired" > "$config"
    changed=true
  fi
  hide_from_git "$checkout"
  has_watchman || return 0
  if is_watched "$checkout"; then
    if [[ "$changed" == true ]]; then
      watchman watch-del "$checkout" >/dev/null
      watchman watch "$checkout" >/dev/null
    fi
  elif dev_is_worktree_repo "$checkout"; then
    watchman watch "$checkout" >/dev/null
  fi
}

check() {
  local checkout=$1
  if [[ "$(cat "$checkout/.watchmanconfig" 2>/dev/null)" != "$(desired_config "$checkout")" ]]; then
    echo "Stale or missing watchman config: $checkout/.watchmanconfig"
    return 1
  fi
  if has_watchman && dev_is_worktree_repo "$checkout" && ! is_watched "$checkout"; then
    echo "Watchman does not watch this worktree as its own root: $checkout"
    return 1
  fi
}

unwatch() {
  local checkout=$1
  has_watchman || return 0
  if is_watched "$checkout"; then
    watchman watch-del "$checkout" >/dev/null
  fi
}

result=0
for checkout in "$@"; do
  "$mode" "$checkout" || result=1
done
exit "$result"
