#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
set -eu
umask 077
# Никаких имён файлов и команд с USB. Источник всегда один и только для чтения.
sh /sd-check >/dev/null
dir=$(mktemp -d /run/clone.XXXXXX)
mkfifo "$dir/pipe"
partclone.ext4 -q -c -s /dev/mmcblk0p1 -o - -L /run/clone.log >"$dir/pipe" 2>/run/clone.err &
pid=$!
trap 'kill "$pid" 2>/dev/null || :; wait "$pid" 2>/dev/null || :; rm -f "$dir/pipe" "$dir/chunk"; rmdir "$dir"' EXIT
exec 4<"$dir/pipe"
i=0
while :; do
    dd bs=4M count=1 iflag=fullblock status=none of="$dir/chunk" <&4
    n=$(stat -c %s "$dir/chunk")
    [ "$n" -gt 0 ] || break
    sum=$(sha256sum "$dir/chunk")
    echo "MIEL BLOCK $i $n ${sum%% *}"
    cat "$dir/chunk"
    IFS= read -r -t 90 ack || exit 1
    [ "$ack" = "OK $i" ] || exit 1
    i=$((i+1))
done
wait "$pid"
[ "$i" -gt 0 ]
echo "MIEL END $i"
