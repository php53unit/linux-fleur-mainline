"""Проверка аппаратного кадра v390: пассивная готовность VCN18."""
from pathlib import Path
import re
import sys

from lk355 import require
from receive345 import valid

frame = Path(sys.argv[1]).read_bytes().strip()
require(valid(frame), "frame")
match = re.search(
    rb" vcn=(\w+(?:-\w+)?) spm=([01]{2}):([0-9a-f]{2}) "
    rb"bus=([0-9a-f]{5}):([0-9a-f]{5}) ccif=([01]) rst=([01]) "
    rb"v18=([01]{3}) wmt=([0-9]{1,3}):([0-9]{1,3}) prof=(ok|bad) "
    rb"xo=([0-3]):([0-9]{1,4}) "
    rb"raw=([0-9a-f]{4}):([0-9a-f]{4}):([0-9a-f]{4}):([0-9a-f]{4}):"
    rb"([0-9a-f]{4}):([0-9a-f]{4})", frame)
require(match, "fields")
values = match.groups()
(status, spm, ctl, bus0, bus1, ccif, rst, v18, wmt0, wmt1, prof,
 xo_mod, xo_hi, r0, r1, r2, r3, r4, r5) = values
require(status == b"ok" and spm == b"00" and ctl == b"12" and
        bus0 == b"00000" and bus1 == b"50000" and ccif == b"0" and
        rst == b"1" and v18 == b"000" and wmt0 == b"5" and wmt1 == b"6" and
        prof == b"ok" and xo_mod == b"3" and xo_hi == b"630" and
        (r0, r1, r2, r3, r4, r5) ==
        (b"0000", b"0000", b"0001", b"0000", b"0c00", b"4edd"), "state")
print("V390_LIVE_OK vcn=%s spm=%s:%s bus=%s:%s ccif=%s rst=%s v18=%s "
      "wmt=%s:%s prof=%s xo=%s:%s raw=%s:%s:%s:%s:%s:%s" % (
          status.decode(), spm.decode(), ctl.decode(), bus0.decode(),
          bus1.decode(), ccif.decode(), rst.decode(), v18.decode(),
          wmt0.decode(), wmt1.decode(), prof.decode(), xo_mod.decode(),
          xo_hi.decode(), r0.decode(), r1.decode(), r2.decode(),
          r3.decode(), r4.decode(), r5.decode()))
