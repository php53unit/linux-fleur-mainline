"""Проверка аппаратного кадра v389: полная матрица ACK и возврат защиты."""
from pathlib import Path
import re
import sys

from lk355 import require
from receive345 import valid

frame = Path(sys.argv[1]).read_bytes().strip()
require(valid(frame), "frame")
match = re.search(
    rb" conn=(\w+(?:-\w+)?) pre=([01]{2}:[0-9a-f]{2}) pulse=([01]{2}) "
    rb"mid=([0-9a-f]{5}:[0-9a-f]{5}) r0=([01]{2}):([0-9a-f]{2}):"
    rb"([0-9a-f]{5}):([0-9a-f]{5}) r1=([01]{2}):([0-9a-f]{2}):"
    rb"([0-9a-f]{5}):([0-9a-f]{5}) r2=([01]{2}):([0-9a-f]{2}):"
    rb"([0-9a-f]{5}):([0-9a-f]{5}) r3=([01]{2}):([0-9a-f]{2}):"
    rb"([0-9a-f]{5}):([0-9a-f]{5}) t0=([0-9a-f]{5}):([0-9a-f]{5}) "
    rb"t1=([0-9a-f]{5}):([0-9a-f]{5}) t2=([0-9a-f]{5}):([0-9a-f]{5}) "
    rb"t3=([0-9a-f]{5}):([0-9a-f]{5}) post=([01]{2}:[0-9a-f]{2}) "
    rb"bus=([0-9a-f]{5}:[0-9a-f]{5})~([0-9a-f]{5}:[0-9a-f]{5}) "
    rb"rst=([01]:[01]) v18=(\w+):(\w+)", frame)
require(match, "fields")
values = match.groups()
(status, pre, pulse, mid, r0s, r0c, r0p, r0a, r1s, r1c, r1p, r1a,
 r2s, r2c, r2p, r2a, r3s, r3c, r3p, r3a, t0p, t0a, t1p, t1a, t2p, t2a,
 t3p, t3a, post, pre_bus, post_bus, rst, pre_v18, post_v18) = values
require(status == b"reprotect-partial" and pre == b"00:12" and
        pulse == b"11" and mid == b"56000:56000" and
        (r0s, r0c, r0p, r0a) == (b"11", b"1e", b"00000", b"50000") and
        (r1s, r1c, r1p, r1a) == (b"11", b"0e", b"00000", b"50000") and
        (r2s, r2c, r2p, r2a) == (b"11", b"0c", b"00000", b"40000") and
        (r3s, r3c, r3p, r3a) == (b"11", b"0d", b"00000", b"00000") and
        (t0p, t0a) == (b"56000", b"56000") and
        (t1p, t1a) == (b"56000", b"56000") and
        (t2p, t2a) == (b"56000", b"46000") and
        (t3p, t3a) == (b"56000", b"56000") and
        post == b"00:12" and pre_bus == post_bus and rst == b"1:1" and
        pre_v18 == b"off" and post_v18 == b"off", "state")
print("V389_LIVE_OK status=%s pre=%s pulse=%d%d mid=%s r0=%s r1=%s "
      "r2=%s r3=%s t0=%s t1=%s t2=%s t3=%s post=%s bus=%s rst=%s v18=%s" % (
          status.decode(), pre.decode(), pulse[0] - 48, pulse[1] - 48,
          mid.decode(), r0a.decode(), r1a.decode(), r2a.decode(),
          r3a.decode(), t0a.decode(), t1a.decode(), t2a.decode(),
          t3a.decode(), post.decode(), pre_bus.decode(), rst.decode(),
          pre_v18.decode()))
