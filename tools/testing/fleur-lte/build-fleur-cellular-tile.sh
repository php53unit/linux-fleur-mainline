#!/bin/bash
set -euo pipefail
: "${PHOSH_SRC:?Укажите исходное дерево Phosh 0.46}"
: "${OUTPUT:?Укажите путь результата}"
cd "$(dirname "$0")"
case ${FLEUR_TILE:-cellular} in
  cellular|data) source="fleur-${FLEUR_TILE:-cellular}-quick-setting.c" ;;
  *) echo "Неизвестная плитка" >&2; exit 2 ;;
esac
aarch64-linux-gnu-gcc -Wall -Wextra -Wno-unused-parameter -Werror=implicit-function-declaration \
  -shared -fPIC -nostdlib $(pkg-config --cflags gtk+-3.0 gio-2.0) \
  -I"$PHOSH_SRC/src" "$source" -o "$OUTPUT"
readelf -h "$OUTPUT" | grep -q 'AArch64'
