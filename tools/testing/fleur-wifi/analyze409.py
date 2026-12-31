"""Разбор последнего подтверждённого этапа MIEL409 без доступа к телефону."""
import errno
from pathlib import Path
import sys

from receive345 import valid


def analyze(frame):
    if not frame.startswith((b"MIEL409 ", b"MIEL410 ")) or not valid(frame):
        raise ValueError("Кадр MIEL409/410 не прошёл проверку")
    # В начале кадра несколько снимков с повторяющимися именами полей.
    # Берём только однозначные поля из хвоста после axidbg.
    fields = dict(item.split("=", 1) for item in
                  frame.decode("ascii").rsplit(" axidbg=", 1)[1].split()[1:])
    stage, code, detail = fields["probe409"].split(":")
    rc = int(code)
    value = int(detail, 16)
    notes = [f"owner={fields['owner']}", f"probe={stage}", f"rc={rc}",
             f"detail={detail}", f"scan={fields['scan']}"]
    if "stp410" in fields:
        notes.append(f"stp={fields['stp410']}")
    if "cal410" in fields:
        notes.append(f"cal={fields['cal410']}")
    if -rc in errno.errorcode:
        notes.append(f"errno={errno.errorcode[-rc]}")
    if stage in ("irq", "wake"):
        notes.append(f"linux_irq={value}")
    elif stage == "own" and rc in (-errno.EIO, -errno.ETIMEDOUT) and value < (1 << 24):
        notes.extend((f"iterations={value >> 3}", f"bus_error={value >> 2 & 1}",
                      f"timeout={value >> 1 & 1}", f"own={value & 1}"))
    elif stage == "fwmap" and value <= 0xffff:
        notes.extend((f"eco={value >> 8}", f"names={value & 255}"))
    elif stage in ("starteid", "startseq", "startstatus"):
        expected, eid, seq, status = bytes.fromhex(detail)
        notes.extend((f"expected={expected}", f"eid={eid}", f"seq={seq}"))
        if stage == "startstatus":
            notes.append(f"status={status}")
    elif stage == "startwait":
        notes.append(f"dbgcr01={detail}")
    elif stage == "txpending" and rc == -errno.ETIMEDOUT:
        notes.extend((f"tx_cidx={value >> 16}", f"tx_didx={value & 65535}"))
    elif stage == "startpoll":
        tc, td = value >> 23, (value >> 14) & 511
        cpu, dma = (value >> 10) & 15, (value >> 6) & 15
        notes.extend((f"tx_cidx={tc}", f"tx_didx={td}", f"rx_cidx={cpu}", f"rx_didx={dma}",
                      f"rx_pending={(dma - cpu - 1) % 16}", f"sync_low={value & 63:02x}",
                      f"ready_bits={(value >> 1) & 3}", f"init_done={(value >> 1) & 1}",
                      f"n9_done={(value >> 2) & 1}"))
    elif stage == "rxdesc":
        notes.append(f"rx_index={value}")
    elif stage == "rxsegment":
        notes.append(f"segment_length={value}")
    elif stage == "startlen":
        notes.append(f"length={value}")
    return " ".join(notes)


if __name__ == "__main__":
    for file in sys.argv[1:]:
        print(analyze(Path(file).read_bytes().strip()))
