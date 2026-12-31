"""Проверка аппаратного кадра v393: управляемый импульс VCN18."""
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
    rb"([0-9a-f]{4}):([0-9a-f]{4}) "
    rb"prov=(\w+) spm=(-?[0-9]+) dev=([01]{2}) gate=([0-9a-f]{4}) "
    rb"rst=(-?[0-9]+) vcn=([01]) wifi=([01]) reg=([01]) "
    rb"volt=(-?[0-9]+) en=(-?[0-9]+) v18=([01]{3}) mods=([01]{4}) "
    rb"sspm=present:(-?[0-9]+):([0-9]+):([0-9]+) "
    rb"pulse=ok pre=([01]{3}) on=([01]{3}) off=([01]{3}) "
    rb"spm=([01]{2}):([0-9a-f]{2}) bus=([0-9a-f]{5}):([0-9a-f]{5}) "
    rb"ccif=([01]) rst=(-?[0-9]+) v18=([01]{3}) "
    rb"wmt=([0-9]{1,3}):([0-9]{1,3}) prof=(ok|bad)",
    frame)
require(match, "fields")
(values) = match.groups()
(status, spm, ctl, bus0, bus1, ccif, rst, v18, wmt0, wmt1, prof,
 xo_mod, xo_hi, r0, r1, r2, r3, r4, r5, pstatus, pspm, dev, gate, prst,
 pvcn, pwifi, preg, volt, en, pv18, mods, src, sblk, ssent,
 pre, on, off, fspm, fctl, fbus0, fbus1, fccif, frst, fv18, fw0, fw1, fprof) = values
require(status == b"ok" and spm == b"00" and ctl == b"12" and
        bus0 == b"00000" and bus1 == b"50000" and ccif == b"0" and
        rst == b"1" and v18 == b"000" and wmt0 == b"5" and wmt1 == b"6" and
        prof == b"ok" and xo_mod == b"3" and xo_hi == b"630" and
        (r0, r1, r2, r3, r4, r5) ==
        (b"0000", b"0000", b"0001", b"0000", b"0c00", b"4edd") and
        pstatus == b"ok" and pspm == b"0" and dev == b"11" and
        gate == b"1fff" and prst == b"0" and pvcn == b"1" and
        pwifi == b"1" and preg == b"1" and volt == b"1800000" and
        en == b"0" and pv18 == b"000" and mods == b"1111" and
        src == b"-61" and sblk == b"0" and ssent == b"0" and
        pre == b"000" and on == b"111" and off == b"000" and
        fspm == b"00" and fctl == b"12" and fbus0 == b"00000" and
        fbus1 == b"50000" and fccif == b"0" and frst == b"1" and
        fv18 == b"000" and fw0 == b"5" and fw1 == b"6" and fprof == b"ok", "state")
print("V393_LIVE_OK vcn=%s prof=%s v18=%s spm=%s:%s bus=%s:%s ccif=%s "
      "rst=%s prov=%s dev=%s gate=%s preg=%s volt=%s en=%s mods=%s "
      "sspm=present:%s:%s:%s pulse=ok pre=%s on=%s off=%s spm=%s:%s "
      "bus=%s:%s ccif=%s rst=%s v18=%s wmt=%s:%s prof=%s" % (
          status.decode(), prof.decode(), v18.decode(), spm.decode(),
          ctl.decode(), bus0.decode(), bus1.decode(), ccif.decode(),
          rst.decode(), pstatus.decode(), dev.decode(), gate.decode(),
          preg.decode(), volt.decode(), en.decode(), mods.decode(),
          src.decode(), sblk.decode(), ssent.decode(),
          pre.decode(), on.decode(), off.decode(), fspm.decode(),
          fctl.decode(), fbus0.decode(), fbus1.decode(), fccif.decode(),
          frst.decode(), fv18.decode(), fw0.decode(), fw1.decode(),
          fprof.decode()))
