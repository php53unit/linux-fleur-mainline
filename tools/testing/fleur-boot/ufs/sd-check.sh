#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
set -eu
sh /card-identity
[ "$(blockdev --getro /dev/mmcblk0)" = 1 ]
[ "$(blockdev --getro /dev/mmcblk0p1)" = 1 ]
sb=/run/super
dd if=/dev/mmcblk0p1 of="$sb" bs=1024 skip=1 count=1 status=none
[ "$(stat -c %s "$sb")" = 1024 ]
hex=$(hexdump -v -e '1/1 "%02x"' "$sb")
[ "$(echo "$hex" | cut -c113-116,209-240)" = 53ef8aa685ecdbc84f43a3245ea50c9dbf89 ]
[ "$(echo "$hex" | cut -c117-120)" = 0100 ] || { echo 'MIEL DIRTY'; exit 1; }
flags=$(echo "$hex" | cut -c193-194)
[ "$((0x$flags & 4))" = 0 ] || { echo 'MIEL JOURNAL'; exit 1; }
word() { od -An -tu4 -j "$1" -N 4 "$sb" | tr -d ' '; }
[ "$(word 24)" = 2 ]
blocks=$(word 4)
free=$(word 12)
[ "$blocks" -gt "$free" ] && [ "$blocks" -le 124967680 ] || exit 1
echo "MIEL SD-READY $(((blocks-free)*4096))"
