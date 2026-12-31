#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Отчёт доступен даже при отказе системной шины.
{
    echo 'MIEL UFS SERVICES BEGIN'
    stat -c '%a %n' /run/systemd /run/systemd/system /run/dbus 2>/dev/null || :
    for unit in dbus.service bluetooth.service NetworkManager.service fleur-cellular-start.service; do
        echo "MIEL UNIT $unit"
        systemctl show "$unit" -p ActiveState -p SubState -p Result -p ExecMainStatus 2>/dev/null || :
    done
    echo 'MIEL DBUS ERRORS'
    journalctl -b -u dbus.service --no-pager -n 20 -o cat 2>/dev/null |
        grep -iE 'failed|error|denied|permission|timed out|socket' | tail -8 || :
    echo 'MIEL UFS SERVICES END'
} >/dev/console 2>&1
