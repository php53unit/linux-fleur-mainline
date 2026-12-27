#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
test "$(id -u)" = 0
ip -4 route show table 12400 | grep -q '^unreachable default'
test "$(ip -4 route get 198.51.100.93 | awk 'NR==1{for(i=1;i<NF;i++)if($i=="dev")print $(i+1)}')" = wlan0
for pair in "fmx0 10.236.121.2" "waydroid0 192.168.240.112"; do
    read -r iface addr <<<"$pair"
    ip -4 route get 198.51.100.93 from "$addr" iif "$iface" | grep -E 'dev ccmni[0-9]+ table 12400'
    ip6tables-legacy -t mangle -C FORWARD -i "$iface" -j DROP
done
# Запрещаем только зарезервированный тестовый адрес. Остальные маршруты
# и активные соединения пользователя остаются прежними.
ip -4 route add unreachable 198.51.100.93/32 table 12400
trap 'ip -4 route del unreachable 198.51.100.93/32 table 12400' EXIT
for pair in "fmx0 10.236.121.2" "waydroid0 192.168.240.112"; do
    read -r iface addr <<<"$pair"
    if err=$(LC_ALL=C ip -4 route get 198.51.100.93 from "$addr" iif "$iface" 2>&1); then exit 1; fi
    grep -Eq 'unreachable|No route to host' <<<"$err"
    echo "$iface mobile route blocked, no fallback"
done
for chain in FMX_TX FLEUR_WD_OUT;do
    iptables-legacy -t mangle -S "$chain" | tail -1 | grep -F -- "-A $chain -j DROP"
done
