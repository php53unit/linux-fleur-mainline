"""Проверяет сформированный гостем кадр и доставку фрагментов через PTY."""
from hashlib import sha256
from pathlib import Path
import os
import pty
import sys
import termios
import time
from concurrent.futures import ThreadPoolExecutor

from lk355 import require
from receive345 import receive, valid


def framed(body):
    return body + b" sha256=" + sha256(body).hexdigest().encode()


frame, = [line for line in Path(sys.argv[1]).read_bytes().splitlines()
          if line.startswith(b"MIEL406 ")]
require(valid(frame), "guest frame")
body = frame.split(b" sha256=", 1)[0]
old = b" axidbg=unknown/unknown"
require(body.endswith(old), "unavailable")
require(not valid(framed(body.removesuffix(old))), "missing field")
require(not valid(framed(body + old)), "duplicate field")
sample = framed(body.removesuffix(old) + b" axidbg=00001234:00000080/00000000:00000000")
master, slave = pty.openpty()
try:
    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(receive, slave, 4, b"MIEL406 ")
        for _ in range(100):
            if not termios.tcgetattr(slave)[3] & termios.ICANON:
                break
            time.sleep(0.01)
        else:
            raise RuntimeError("PTY")
        os.write(master, frame + b"\n")
        require(future.result() == frame, "guest frame through PTY")
    require(valid(sample), "zero is valid")
finally:
    os.close(master)
    os.close(slave)
print("V406_USB_REPORT_OK guest=unknown model=zero malformed=rejected")
