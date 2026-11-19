#!/bin/bash

DEV_NODE_LIB=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

dev_node_path() {
    local bin_directory
    bin_directory=$(python3 -B "$DEV_NODE_LIB/node_version.py" "$1") || return 1
    if [[ -n "$bin_directory" ]]; then
        printf '%s\n' "$bin_directory:$PATH"
    else
        printf '%s\n' "$PATH"
    fi
}
