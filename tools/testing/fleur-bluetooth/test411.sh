#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
for compiler in "${CC:-cc}" aarch64-linux-gnu-gcc; do
    "$compiler" -std=c11 -Wall -Wextra -Werror -static "$lab/test-stp411.c" -o "$out/test"
    if [[ "$compiler" == "${CC:-cc}" ]]; then
        "$out/test"
    fi
done
