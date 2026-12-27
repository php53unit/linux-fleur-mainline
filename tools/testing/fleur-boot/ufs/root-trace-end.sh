# SPDX-License-Identifier: GPL-2.0-only
if [ -n "${trace_pid:-}" ]; then
    echo 'MIEL TRACE HANDOFF'
    sleep 2
    exec </dev/console >/dev/console 2>&1
    kill "$trace_pid" "$console_pid" 2>/dev/null || :
    wait "$trace_pid" 2>/dev/null || :
    wait "$console_pid" 2>/dev/null || :
    echo 'MIEL TRACE CLOSED'
fi
# Освобождаем только собственный диагностический gadget для miel-usb в Debian.
g=/sys/kernel/config/usb_gadget/miel
if [ "$(cat "$g/strings/0x409/product" 2>/dev/null)" = "Miel USB inventory A" ]; then
    if [ -n "$(cat "$g/UDC")" ]; then
        echo "" >"$g/UDC" || :
    fi
    rm -f "$g/configs/c.1/acm.usb0" || :
    rmdir "$g/configs/c.1" "$g/functions/acm.usb0" "$g/strings/0x409" "$g" 2>/dev/null ||
        echo "MIEL TRACE USB CLEANUP FAILED" >/dev/console
fi
trap - EXIT
