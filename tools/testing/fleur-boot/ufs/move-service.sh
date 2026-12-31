#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Одна попытка записи за загрузку. При ошибке остаётся проверка и журнал.
mode=idle
armed=no
used=no
while :; do
    if ! IFS= read -r -n 48 cmd; then sleep 1; continue; fi
    case "$cmd:$mode" in
        'MIEL STATUS:'*) echo "MIEL SERVICE A $mode" ;;
        'MIEL UFS:idle')
            mode=locked
            if sh /usb-ufs; then mode=ufs; else echo 'MIEL ERROR UFS'; fi ;;
        'MIEL PROBE:ufs')
            rm -f /run/probed
            if sh /move probe; then echo 'MIEL DONE'; else echo 'MIEL ERROR PROBE'; fi ;;
        'MIEL TEST:ufs')
            armed=no
            if sh /move test; then armed=yes; echo 'MIEL DONE'; else echo 'MIEL ERROR TEST'; fi ;;
        'MIEL LOAD '*:ufs)
            if [ ! -f /run/probed ] || [ "$used $armed" != 'no yes' ] || [ "$cmd" != "MIEL LOAD $(cat /move.tag)" ]; then
                echo 'MIEL DENIED'
                continue
            fi
            armed=no
            used=yes
            if sh /move load; then echo 'MIEL DONE'; else echo 'MIEL ERROR LOAD'; fi ;;
        'MIEL VERIFY:ufs')
            if sh /move verify; then echo 'MIEL DONE'; else echo 'MIEL ERROR VERIFY'; fi ;;
        'MIEL LOG:'*)
            dmesg | grep -iE 'miel[_-]ufs|ufshcd|ufs.mphy|ufs.phy|scsi host|I/O error|SCSI error|timed out|unresolved symbol' | tail -32
            for path in /sys/kernel/debug/ufshcd/*/stats; do
                [ -f "$path" ] && cat "$path"
            done
            echo 'MIEL LOG END' ;;
        'MIEL REBOOT:ufs'|'MIEL REBOOT:locked')
            echo 'MIEL REBOOTING'
            sleep 1
            reboot -f ;;
        *) echo 'MIEL DENIED' ;;
    esac
done
