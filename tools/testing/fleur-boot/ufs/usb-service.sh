#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Команды разделены по режимам. Другой режим доступен только после перезагрузки.
mode=idle
while :; do
    if ! IFS= read -r -n 48 cmd; then sleep 1; continue; fi
    case "$cmd:$mode" in
        'MIEL STATUS:'*) echo "MIEL SERVICE A $mode" ;;
        'MIEL SD:idle')
            mode=locked
            echo 'MIEL SD PREPARE'
            if sh /sd-prepare; then mode=sd; else echo 'MIEL ERROR SD'; fi ;;
        'MIEL SD:sd') sh /sd-check || echo 'MIEL ERROR SD' ;;
        'MIEL COPY:sd') sh /usb-copy || echo 'MIEL ERROR COPY' ;;
        'MIEL UFS:idle')
            mode=ufs
            sh /usb-ufs || echo 'MIEL ERROR UFS' ;;
        'MIEL LOG:'*)
            dmesg | grep -iE 'miel[_-](sd|ufs|pwrap)|ufshcd|ufs.mphy|ufs.phy|mmc0:|scsi host' | tail -40
            echo 'MIEL LOG END' ;;
        'MIEL REBOOT:sd'|'MIEL REBOOT:ufs'|'MIEL REBOOT:locked')
            echo 'MIEL REBOOTING'
            sleep 1
            reboot -f ;;
        *) echo 'MIEL DENIED' ;;
    esac
done
