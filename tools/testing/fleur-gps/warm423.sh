#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Сборка для mnld v22. Тест совместимости старого варианта остаётся в compat420.sh.
set -eu
out=$(realpath "$1")
qemu=$(realpath "$2")
mnld=$(realpath "$3")
cd "$(dirname "$0")"
test "$(sha256sum "$mnld" |cut -d' ' -f1)" = a1316311e8b3be209308b1ae91decbe4cff785a3b98e1e9f4ad2902901450208
cc=${CROSS_COMPILE:-aarch64-linux-gnu-}gcc
gcc -O2 -Wall -Werror -DTEST_WARM423 warm423.c -o "$out/test-warm"
"$out/test-warm" "$mnld"
"$cc" -O2 -Wall -Werror -static -DTEST_WARM423 warm423.c -o "$out/test-warm-arm"
"$qemu" "$out/test-warm-arm" "$mnld"
name=libfleur-gnss-cxx.so
"$cc" -nostdlib -fPIC -shared -O2 -Wall -Werror -Wl,-soname,"$name" \
    -Wl,-z,relro,-z,now,-z,defs,-z,noexecstack,-z,max-page-size=16384 \
    compat420.c warm423.c "$out/libc.so" -o "$out/$name"
test "$(readelf -d "$out/$name" | awk -F'[][]' '/NEEDED/{print $2}')" = libc.so
test "$(nm -D --defined-only "$out/$name" | awk '{print $3}')" = "_ZNSt3__122__libcpp_verbose_abortEPKcz
usleep"
echo 'GNSS warm start ARM64 OK'
