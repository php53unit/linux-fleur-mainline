#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# VENDOR, 64-битные libc.so bionic и libc++.so VNDK33, qemu-aarch64-static, OUT
set -euo pipefail
vendor=$(realpath -e "$1")
bionic=$(realpath -e "$2")
vndk=$(realpath -e "$3")
qemu=$(realpath -e "$4")
out=$(realpath -m "$5")
mkdir "$out"
cd "$(dirname "$0")"
lib="$vendor/lib64"
ccflags="-O2 -Wall -Werror -fPIC"
gcc $ccflags -DTEST421 hidl421.c -o "$out/host-hidl"
"$out/host-hidl"
aarch64-linux-gnu-gcc $ccflags -DTEST421 -static hidl421.c -o "$out/arm-hidl"
"$qemu" "$out/arm-hidl"

aarch64-linux-gnu-gcc $ccflags -nostdlib -pie \
    -Wl,-e,fleur421_start,--dynamic-linker=/system/bin/linker64,-z,now,-z,relro,-z,noexecstack,--allow-shlib-undefined \
    hidl421.c "$lib/hw/android.hardware.gnss@2.1-impl-mediatek.so" "$lib/android.hardware.gnss@2.1.so" "$lib/libhidlbase.so" "$vndk" "$bionic" -o "$out/fleur-hidl421"
readelf -d "$out/fleur-hidl421"|grep NEEDED
cd "$out"
sha256sum -c - <<'SHA'
7411164602bfcdfa29641126e9a7912a74bda0cf90bc5441611dc92ff1ef442f  fleur-hidl421
SHA

