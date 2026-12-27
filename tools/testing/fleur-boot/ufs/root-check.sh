#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
set -eu
. /platform
fail() {
    echo "MIEL-UFS REJECT $1"
    exit 1
}

readonly_dev() {
    blockdev --setro "$1" && [ "$(blockdev --getro "$1")" = 1 ] || fail lock
}

# Не полагаемся на букву sdX и не подбираем корень по UUID со всех носителей.
# Даём SCSI завершить перечисление LUN до проверки уникальности.
tries=0
while :; do
    seen=
    for disk in /sys/block/*; do
        is_ufs "$disk" || continue
        for part in "$disk"/*/partition; do
            [ -f "$part" ] || continue
            seen="$seen $part"
        done
    done
    if [ -n "$seen" ] && [ "$seen" = "${prev:-}" ]; then break; fi
    [ "$tries" -lt 15 ] || fail timeout
    tries=$((tries + 1))
    prev=$seen
    sleep 1
done

candidate=
for disk in /sys/block/*; do
    is_ufs "$disk" || continue
    readonly_dev "/dev/${disk##*/}"
    for entry in "$disk"/*/partition; do
        [ -f "$entry" ] || continue
        part=${entry%/*}
        readonly_dev "/dev/${part##*/}"
        grep -qx 'PARTNAME=userdata' "$part/uevent" || continue
        [ -z "$candidate" ] || fail ambiguous
        candidate=$part
    done
done
[ -n "$candidate" ] || fail missing
part=$candidate
disk=${part%/*}
dev=/dev/${part##*/}
parent=/dev/${disk##*/}
[ "$(cat "$part/partition")" = 59 ] || fail number
[ "$(blockdev --getss "$parent")" = 4096 ] || fail sector
for pair in 34:boot_a 52:boot_b 58:super; do
    grep -qx "PARTNAME=${pair#*:}" "$disk/${disk##*/}${pair%:*}/uevent" || fail siblings
done
id=$(sed -n 's/^PARTUUID=//p' "$part/uevent")
echo "$id" | grep -Eq '^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$' || fail partuuid
start=$(cat "$part/start")
size=$(cat "$part/size")
total=$(cat "$disk/size")
[ "$start" -gt 0 ] && [ "$size" -gt 0 ] && [ "$((start+size))" -lt "$total" ] || fail bounds
[ "$(blockdev --getsz "$dev")" = "$size" ] || fail capacity
echo "MIEL-UFS MAP $id $start $size $total"
# У диагностического образа нет манифеста и пути к монтированию.
[ -f /root-map ] || exit 0
read -r uuid expected </root-map
[ "$expected" = "$id $start $size $total" ] || fail layout
head=$(dd if="$dev" bs=1024 skip=1 count=1 status=none | hexdump -v -e '1/1 "%02x"')
[ "${#head}" = 2048 ] || fail short
[ "$(echo "$head" | cut -c113-116,209-240)" = "53ef$(echo "$uuid" | tr -d '-')" ] || fail ext4
# Разрешаем первый старт только с чистой копии без ожидающего повтора журнала.
[ "$(echo "$head" | cut -c117-120)" = 0100 ] || fail dirty
flags=$(echo "$head" | cut -c193-194)
recovery=$((0x$flags & 4))

trap 'umount /newroot 2>/dev/null || :; blockdev --setro "$dev"; blockdev --setro "$parent"' EXIT
mount -t ext4 -o ro,noload,noexec,nodev,nosuid "$dev" /newroot || fail mount
# При первом старте маркера ещё нет. Проверим весь раздел до записи маркера.
marker=/newroot/.miel-ufs-ready
first=0
if [ -e "$marker" ] || [ -L "$marker" ]; then
    [ -f "$marker" ] && [ ! -L "$marker" ] && [ "$(stat -c %s "$marker")" = 37 ] &&
        [ "$(cat "$marker")" = "$uuid" ] || fail marker
else
    first=1
fi
for d in dev sys proc run usr usr/lib usr/lib/systemd etc; do
    [ -d "/newroot/$d" ] && [ ! -L "/newroot/$d" ] || fail dirs
done
target=/newroot/usr/lib/systemd/systemd
[ -f "$target" ] && [ ! -L "$target" ] && [ "$((0$(stat -c %a "$target") & 0111))" -ne 0 ] || fail init
# Запись / в fstab должна указывать на новую ФС. Случайный возврат к SD запрещён.
[ ! -L /newroot/etc/fstab ] && awk -v id="UUID=$uuid" '
    /^[[:space:]]*#/ { next }
    $2 == "/" { n++; if ($1 != id || $3 != "ext4") bad=1 }
    END { exit !(n == 1 && !bad) }
' /newroot/etc/fstab || fail fstab
umount /newroot

unlock_target() {
    # Родитель разблокируется первым, остальные разделы сохраняют защиту.
    blockdev --setrw "$parent" || fail unlock
    for entry in "$disk"/*/partition; do
        [ -f "$entry" ] || continue
        other=${entry%/*}
        [ "$(blockdev --getro "/dev/${other##*/}")" = 1 ] || fail unlocked
    done
    blockdev --setrw "$dev" || fail unlock
}

if [ "$recovery" != 0 ]; then
    # Журнал разрешаем проиграть только у ранее проверенного корня A.
    [ "$first" = 0 ] || fail recovery
    echo "MIEL-UFS JOURNAL RECOVERY"
    unlock_target
    mount -t ext4 -o ro,nodev,nosuid,noexec "$dev" /newroot || fail journal
    umount /newroot || fail journal-umount
    blockdev --setro "$dev"
    blockdev --setro "$parent"
    head=$(dd if="$dev" bs=1024 skip=1 count=1 status=none | hexdump -v -e '1/1 "%02x"')
    [ "${#head}" = 2048 ] &&
        [ "$(echo "$head" | cut -c113-116,209-240)" = "53ef$(echo "$uuid" | tr -d '-')" ] &&
        [ "$(echo "$head" | cut -c117-120)" = 0100 ] || fail journal-super
    flags=$(echo "$head" | cut -c193-194)
    [ "$((0x$flags & 4))" = 0 ] || fail journal-incomplete
    echo "MIEL-UFS JOURNAL OK"
fi
if [ "$first" = 1 ]; then
    echo "MIEL-UFS FIRST VERIFY"
    LD_LIBRARY_PATH=/lib:/lib/aarch64-linux-gnu /move-io verify "$dev" "$size" || fail verify
fi
# BLKROSET для диска перекрывает флаги разделов. Остальные остаются под защитой.
unlock_target
mount -t ext4 -o rw,noatime "$dev" /newroot || fail remount
if [ "$first" = 1 ]; then
    # Маркер создаётся только после полной сверки и проверки fstab.
    (set -C; printf '%s\n' "$uuid" >"$marker") || fail marker-write
    sync
fi
touch /run/root-ready
trap - EXIT
