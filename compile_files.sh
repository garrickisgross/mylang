#!/usr/bin/env bash

set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"

shopt -s nullglob

files=(testfiles/*.my)

if (( ${#files[@]} == 0 )); then
    echo "No Mylang source files found."
    exit 1
fi

python3 src/mylang.py "${files[@]}"