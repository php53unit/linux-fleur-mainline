#!/usr/bin/env python3
"""Показать метаданные RPC и управляющих пакетов из /proc/ccci_dump."""
import argparse
import re
import sys

GROUP = re.compile(
    rb"dump ((?:rx|tx)q[0-9]+) packet history, ptr=(\d+)\n"
    rb"((?:[0-9A-F]{8} [0-9A-F]{8} [0-9A-F]{8} [0-9A-F]{8}[^\n]*\n)*)"
)
ROW = re.compile(
    rb"[0-9A-F]{8} ([0-9A-F]{8}) ([0-9A-F]{8}) "
    rb"([0-9A-F]{8})\s+(\d+\.\d+)"
)


def parse_history(data):
    # CCCI хранит переводы строк в текстовом виде.
    groups = {}
    for match in GROUP.finditer(data.replace(b"\\n", b"\n")):
        if match[1] not in (b"rxq1", b"txq1"):
            continue
        rows = []
        for row in ROW.finditer(match[3]):
            length, word = int(row[1], 16), int(row[2], 16)
            channel = word & 0xffff
            if channel in (32, 33):
                rows.append(((word >> 16) & 0x7fff, length, float(row[4])))
        groups[match[1].decode()] = rows
    return groups



def parse_control_history(data):
    """Извлечь только заголовки управляющего канала, без полезных данных."""
    groups = {}
    for match in GROUP.finditer(data.replace(b"\\n", b"\n")):
        rows = []
        for row in ROW.finditer(match[3]):
            message, word, reserved = (int(row[i], 16) for i in (1, 2, 3))
            if word & 0xffff in (0, 1):
                rows.append((message, reserved, float(row[4])))
        groups[match[1].decode()] = rows
    return groups


def parse_journal_events(data):
    """Извлечь только метаданные обмена из journalctl -o short-monotonic."""
    events = []
    for line in data.splitlines():
        stamp = re.search(rb"\[\s*(\d+\.\d+)\]", line)
        if not stamp:
            continue
        rpc = re.search(
            rb"fleur-ccci: RPC (request|response) op=(0x[0-9a-fA-F]+)"
            rb"(?: (?:index=\d+ args=\d+|len=\d+ queued))", line)
        fs = re.search(rb"fleur-ccci: FS request op=(0x[0-9a-fA-F]+) len=(\d+)", line)
        fs_length = re.search(rb"fleur-ccci: FS request len=(\d+)", line)
        if rpc:
            event = "RPC " + rpc[1].decode() + " op=" + rpc[2].decode()
        elif fs:
            event = "FS request op=" + fs[1].decode() + " len=" + fs[2].decode()
        elif fs_length:
            event = "FS request len=" + fs_length[1].decode()
        elif b"MD_BOOT_HS2_FAIL" in line:
            event = "HS2 timeout"
        elif b"send runtime data 0" in line:
            event = "runtime sent"
        else:
            continue
        events.append((float(stamp[1]), event))
    return events


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--journal", action="store_true",
                        help="читать journalctl -k -o short-monotonic")
    args = parser.parse_args()
    data = sys.stdin.buffer.read()
    if args.journal:
        for timestamp, event in parse_journal_events(data):
            print(f"{timestamp:.6f} {event}")
        return
    groups = parse_history(data)
    for name in ("rxq1", "txq1"):
        rows = groups.get(name, [])
        print(f"{name}: {len(rows)} RPC-записей")
        for seq, length, timestamp in sorted(rows, key=lambda row: row[2]):
            print(f"  seq={seq} len={length} time={timestamp:.6f}")

    for name, rows in sorted(parse_control_history(data).items()):
        for message, reserved, timestamp in sorted(rows, key=lambda row: row[2]):
            # В TX поле data[1] может содержать размер runtime, а не ID команды.
            field = "id" if name.startswith("rx") else "data1"
            print(f"  {name} control {field}={message:#x} reserved={reserved:#x} time={timestamp:.6f}")


if __name__ == "__main__":
    main()
