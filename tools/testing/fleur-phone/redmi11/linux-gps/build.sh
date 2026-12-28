#!/bin/bash
set -eu
t=$PWD/../.gtpulse-build/tool
LD_LIBRARY_PATH=$t/usr/lib/aarch64-linux-gnu "$t/usr/bin/aarch64-linux-gnu-gcc-14" --sysroot="$t" -B"$PWD/../.gtpulse-build/bin/" -fPIC -O2 -shared -nostdlib -o properties.so properties.c
