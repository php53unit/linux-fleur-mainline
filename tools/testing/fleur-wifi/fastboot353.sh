#!/bin/sh
# Только getvar выбранного устройства. Не выводим серийный номер и сырые ответы.
set -eu
export LC_ALL=C
fail() { echo "V353_STOP $1" >&2; exit 1; }
[ "$#" -eq 1 ] || fail serial-required
case "$1" in ''|-*|*[!a-zA-Z0-9_.-]*) fail invalid-serial ;; esac
serial=$1

read_var() {
    reply=$(timeout -k 2 8 fastboot -s "$serial" getvar "$1" 2>&1) || return 1
    printf '%s\n' "$reply" | awk -v key="$1:" '
        { sub(/\r$/, ""); sub(/^\(bootloader\)[ \t]*/, "") }
        /^Finished\. Total time: [0-9.]+s$/ || /^$/ {next}
        index($0,key)==1 {
            value=substr($0,length(key)+1)
            sub(/^[ \t]+/,"",value); sub(/[ \t]+$/,"",value)
            n++; next
        }
        {bad=1}
        END {if (bad || n!=1 || !length(value)) exit 1; print value}'
}

expect() {
    actual=$(read_var "$1") || fail "$1-unavailable"
    [ "$actual" = "$2" ] || fail "$1-mismatch"
    echo "$1=$actual"
}

expect product miel
expect is-userspace no
expect current-slot b
expect unlocked yes
expect slot-count 2
expect has-slot:boot yes
size=$(read_var partition-size:boot_b) || fail boot_b-unavailable
# Плата возвращала 4000000 без префикса. Исключаем неоднозначное десятичное чтение.
printf '%s\n' "$size" | grep -Eq '^(0[xX])?0*4000000$' || fail boot_b-size-mismatch
echo 'boot_b=67108864'
version=$(read_var version-bootloader) || fail version-bootloader-unavailable
case "$version" in
    unknown|UNKNOWN|*[!a-zA-Z0-9_.+-]*) fail version-bootloader-invalid ;;
esac
echo "version-bootloader=$version"
# В этом LK slot-unbootable отражает только нулевой приоритет.
snapshot() {
    for slot in a b; do
        for field in successful unbootable retry-count; do
            key=slot-$field:$slot
            value=$(read_var "$key") || return 1
            case "$field:$value" in
                successful:yes|successful:no|unbootable:yes|unbootable:no|retry-count:[0-7]) ;;
                *) return 1 ;;
            esac
            printf '%s=%s\n' "$key" "$value"
        done
    done
}
first=$(snapshot) || fail slots-unavailable
second=$(snapshot) || fail slots-unavailable
[ "$first" = "$second" ] || fail slots-changed
# Не принимаем снимок, если режим или слот изменился при опросе.
expect is-userspace no
expect current-slot b
printf '%s\n' "$first" | awk -F= '
    {print}
    /^slot-unbootable:/ {
        split($1, parts, ":")
        print "priority-range:" parts[2] "=" ($2=="yes" ? "0" : "1-15")
    }'
result=$(printf '%s\n' "$first" | sh "$(dirname "$0")/slots369.sh") || fail "slots-$result"
[ "$result" = metadata-only ] || fail slots-unverified
echo V370_SLOTS_OK
echo V353_GETVAR_OK
