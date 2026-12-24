"""Отдельный RAM-вариант для пассивной выгрузки через ACM."""
from pathlib import Path
import subprocess


def prepare(payloads, items, version):
    init = payloads["init"]
    first = init.index(b"    for n in $(seq 1 15); do")
    last = init.index(b'fi\necho "MIEL-SD RAM_FALLBACK"', first)
    init = init[:first] + b'fi\n/report345 || echo "MIEL345 NO_REPORT" >/dev/console\n' + init[last+3:]
    usb = items["usb-diag"][1]
    # Оставляем исходную проверку UDC и настройку ACM без ECM и ssh-up.
    usb = (usb[:usb.index(b"\n", usb.index(b"configs/c.1/acm.usb0"))]
           .replace(b" functions/ecm.usb0", b"").replace(b"Miel v9 ACM ECM", b"Miel v345 ACM")
           + b'\n' + usb[usb.index(b"port=/dev/ttyGS0"):usb.index(b'log "BOUND')]
           + b'''log "BOUND udc=$id"
while :; do
    while busybox stty raw -echo <&3; do
        if test -f /run/frame345; then
            busybox cat /run/frame345 >&3 || break
        fi
        busybox sleep 1
    done 3<>"$port" 2>/dev/null || :
    busybox sleep 1
done
''')
    if any(word in init + usb for word in (b"/sd-root", b"/handoff", b"ecm.usb0", b"/ssh-up")):
        raise ValueError("not ACM-only")
    for script in (init, usb):
        subprocess.run(["dash", "-n"], input=script, check=True)
    report = Path(__file__).with_name("report345").read_bytes()
    if version in ("346", "347", "348", "351"):
        # Вставляем поля до вычисления суммы, сохраняя прежний путь в RAM.
        extra = Path(__file__).with_name("fields346").read_bytes()
        if version in ("347", "348"):
            extra = extra[:extra.index(b'body="')]+Path(__file__).with_name("fields347").read_bytes()
        if version == "351":
            extra = Path(__file__).with_name("fields351").read_bytes()
            extra += Path(__file__).with_name("fields347").read_bytes()
        if version == "348":
            marker = b'body="$body $emi'
            extra = extra.replace(marker, Path(__file__).with_name("fields348").read_bytes() + marker)
        report = report.replace(b"MIEL345", f"MIEL{version}".encode()).replace(b"\nsum=", b"\n" + extra + b"\nsum=")
        usb = usb.replace(b"Miel v345", f"Miel v{version}".encode())
        init = init.replace(b"MIEL345", f"MIEL{version}".encode())
    subprocess.run(["dash", "-n"], input=report, check=True)
    payloads.update({"init": init, "usb-diag": usb, "report345": report})
