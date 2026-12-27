# SPDX-License-Identifier: GPL-2.0-only
# Этапы должны быть видны и без USB. Подробности остаются в кольце ядра.
exec </dev/console >/dev/console 2>&1
echo 4 >/proc/sys/kernel/printk || :
echo 'MIEL TRACE START'
sh /usb-open || echo 'MIEL TRACE USB UNAVAILABLE' >/dev/console
if [ -c /dev/ttyGS0 ]; then
    : >/run/ufs-boot.log
    mkfifo /run/ufs-trace.pipe
    tee -a /run/ufs-boot.log /dev/console </run/ufs-trace.pipe >/dev/null 2>&1 &
    console_pid=$!
    (
        # При TERM закрываем и дочерний tail, иначе удаление ACM ждёт ttyGS0.
        stopping=0
        writer=
        stop_trace_writer() {
            stopping=1
            if [ -n "$writer" ]; then
                kill "$writer" 2>/dev/null || :
            fi
        }
        trap stop_trace_writer TERM
        while [ "$stopping" = 0 ]; do
            tail -f /run/ufs-boot.log >/dev/ttyGS0 2>/dev/null &
            writer=$!
            # Сигнал мог прийти до присваивания PID.
            if [ "$stopping" = 1 ]; then stop_trace_writer; fi
            wait "$writer" 2>/dev/null || :
            if [ "$stopping" = 1 ]; then
                # TERM прерывает wait до закрытия дескриптора.
                wait "$writer" 2>/dev/null || :
                break
            fi
            writer=
            sleep 1
        done
    ) &
    trace_pid=$!
    exec >/run/ufs-trace.pipe 2>&1
else
    trace_pid=
fi
trap 'rc=$?; echo "MIEL TRACE EXIT $rc"; while :; do sleep 60; done' EXIT
