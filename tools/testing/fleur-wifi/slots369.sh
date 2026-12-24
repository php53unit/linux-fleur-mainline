#!/bin/sh
# Только нормализованный снимок key=value на stdin. Команд устройству нет.
set -eu
awk -F= '
NF != 2 || $1 !~ /^slot-(successful|unbootable|retry-count):[ab]$/ || seen[$1]++ {bad=1; next}
$1 ~ /^slot-retry-count:/ && $2 !~ /^[0-7]$/ {bad=1}
$1 !~ /^slot-retry-count:/ && $2 !~ /^(yes|no)$/ {bad=1}
{value[$1]=$2}
END {
    if (bad || NR != 6) {print "unknown"; exit 1}
    for (i=1; i<=2; i++) {
        s=substr("ab",i,1)
        ok=value["slot-successful:" s]=="yes"
        blocked=value["slot-unbootable:" s]=="yes"
        left=value["slot-retry-count:" s]+0
        if (ok && blocked) {print "conflict"; exit 1}
        if (s=="a" && (!ok || blocked)) stop="a-unconfirmed"
        if (s=="b" && !stop && (blocked || (!ok && !left))) stop="b-unconfirmed"
    }
    if (stop) {print stop; exit 1}
    print "metadata-only"
}'
