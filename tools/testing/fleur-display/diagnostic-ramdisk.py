#!/usr/bin/env python3
"""Заменить только USB-отчёт в исходном initramfs на вывод состояния DRM."""
import argparse
import gzip
import struct
from pathlib import Path

REPORT = b'''
# Diagnostic boot does not write partitions.
while :; do
    {
        echo "FLEUR_DRM_BEGIN"
        busybox uname -r
        busybox mount -t debugfs debugfs /sys/kernel/debug 2>/dev/null || :
        if [ -r /sys/kernel/debug/devices_deferred ]; then
            echo "FLEUR_DEFERRED"
            busybox cat /sys/kernel/debug/devices_deferred
        fi
        busybox ls -l /dev/dri /sys/class/drm 2>/dev/null || :
        for f in /sys/class/drm/card*-*/status; do
            [ -f "$f" ] && { echo "$f"; busybox cat "$f"; }
        done
        busybox dmesg | busybox grep -iE 'drm|dsi|iommu|mediatek.*(disp|mmsys)|fleur.*panel|backlight|deferred' | busybox grep -vE 'fault type=|callbacks suppressed' | busybox tail -160 || :
        echo "FLEUR_DRM_END"
    } >/dev/ttyGS0 2>/dev/null || :
    busybox sleep 15
done
'''


def newc_file(name, content):
    # Файл добавляется перед TRAILER!!! с выравниванием формата newc.
    name = name.encode() + b"\0"
    fields = (0, 0o100755, 0, 0, 1, 0, len(content), 0, 0, 0, 0, len(name), 0)
    entry = b"070701" + b"".join(f"{value:08x}".encode() for value in fields) + name
    entry += b"\0" * (-len(entry) % 4)
    entry += content
    return entry + b"\0" * (-len(entry) % 4)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--continue-boot", action="store_true", help="Сохранить обычную загрузку после запуска отчёта")
    parser.add_argument("--framebuffer-test", type=Path, help="Статический тест fbdev для ARM64")
    args = parser.parse_args()
    data = gzip.decompress(args.source.read_bytes())
    out = bytearray()
    pos = 0
    found = False
    added_test = False
    while pos < len(data):
        header = data[pos:pos + 110]
        if header[:6] != b"070701" or len(header) != 110:
            raise ValueError("Ожидался архив newc")
        size = int(header[54:62], 16)
        namesize = int(header[94:102], 16)
        name_end = pos + 110 + namesize
        name = data[pos + 110:name_end].rstrip(bytes([0]))
        start = (name_end + 3) & ~3
        end = (start + size + 3) & ~3
        if end > len(data):
            raise ValueError("Повреждённый архив")
        if name == b"usb-diag":
            if found:
                raise ValueError("Повторный usb-diag")
            script = data[start:start + size]
            marker = b'log "BOUND udc=$id"\n'
            if script.count(marker) != 1:
                raise ValueError("Неизвестная версия usb-diag")
            prefix, suffix = script.split(marker)
            report = REPORT
            if args.framebuffer_test:
                # Сохраняем результат до открытия ACM, чтобы он не потерялся при загрузке.
                setup = (
                    b"/fleur-fb-pattern >/tmp/fleur-fb-result 2>&1\n"
                    b"echo fb-pattern-exit=$? >>/tmp/fleur-fb-result\n"
                )
                report = report.replace(b"while :; do", setup + b"while :; do")
                details = (
                    b'echo FLEUR_FB_RESULT\n'
                    b'busybox cat /tmp/fleur-fb-result 2>/dev/null || :\n'
                    b'for f in /sys/class/graphics/fb0/name /sys/class/graphics/fb0/virtual_size '
                    b'/sys/class/graphics/fb0/bits_per_pixel /sys/class/graphics/fb0/stride '
                    b'/sys/class/backlight/*/brightness /sys/class/backlight/*/actual_brightness; do\n'
                    b'    [ -f "$f" ] && { echo "$f"; busybox cat "$f"; }\n'
                    b'done\n'
                    b'if [ -r /sys/kernel/debug/dri/0/state ]; then\n'
                    b'    echo FLEUR_DRM_STATE\n'
                    b'    busybox cat /sys/kernel/debug/dri/0/state\n'
                    b'fi\n'
                )
                report = report.replace(b'        echo "FLEUR_DEFERRED"', b'        ' + details + b'        echo "FLEUR_DEFERRED"')
            if args.continue_boot:
                # Фоновый отчёт оставляет штатный USB-обмен и Wi-Fi доступными.
                report = report.replace(b"while :; do", b"for iteration in 1 2 3 4 5 6; do")
                replacement = prefix + marker + b"(\n" + report + b") &\n" + suffix
            else:
                replacement = prefix + marker + report
            h = bytearray(header)
            h[54:62] = f"{len(replacement):08x}".encode()
            out.extend(h)
            out.extend(data[pos + 110:start])
            out.extend(replacement)
            out.extend(b"\0" * (-len(out) % 4))
            found = True
        else:
            if name == b"TRAILER!!!" and args.framebuffer_test:
                out.extend(newc_file("fleur-fb-pattern", args.framebuffer_test.read_bytes()))
                added_test = True
            out.extend(data[pos:end])
        pos = end
        if name == b"TRAILER!!!":
            out.extend(data[pos:])
            break
    if not found:
        raise ValueError("usb-diag отсутствует")
    if args.framebuffer_test and not added_test:
        raise ValueError("TRAILER отсутствует")
    args.output.write_bytes(gzip.compress(out, mtime=0))


if __name__ == "__main__":
    main()
