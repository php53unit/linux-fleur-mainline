#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Аргументы — каталог с libc.so из bionic и путь к qemu-aarch64-static.
set -eu
ulimit -c 0
out=$(realpath "$1")
qemu=$(realpath "$2")
cd "$(dirname "$0")"
cc=${CROSS_COMPILE:-aarch64-linux-gnu-}gcc
gcc -Wall -Werror -DTEST_COMPAT420 compat420.c -o "$out/test-native"
"$out/test-native"
"$cc" -Wall -Werror -static -DTEST_COMPAT420 compat420.c -o "$out/test-arm64"
"$qemu" "$out/test-arm64"
name=libfleur-gnss-cxx.so
"$cc" -nostdlib -fPIC -shared -O2 -Wall -Werror -Wl,-soname,"$name" \
    -Wl,-z,relro,-z,now,-z,defs,-z,noexecstack,-z,max-page-size=16384 \
    compat420.c "$out/libc.so" -o "$out/$name"
test "$(readelf -d "$out/$name" | awk -F'[][]' '/NEEDED/{print $2}')" = libc.so
test "$(nm -D --defined-only "$out/$name" | awk '{print $3}')" = _ZNSt3__122__libcpp_verbose_abortEPKcz
test "$(nm -D --undefined-only "$out/$name" | awk '{print $2}')" = abort@LIBC
echo 'GNSS compatibility ARM64 OK'
