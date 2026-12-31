"""Проверка аппаратного кадра v396: изолированный цикл CONN с VCN18."""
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
    rb"load=ok pre=([01]{2}):([0-9a-f]{2}) bus=([0-9a-f]{5}):([0-9a-f]{5}) "
    rb"mid=([0-9a-f]{5}):([0-9a-f]{5}) "
    rb"v18=([01]{3}):([01]{3}):([01]{3}) pulse=([01]{2}) "
    rb"pwr=([01]{2}):([0-9a-f]{2}):([0-9a-f]{5}):([0-9a-f]{5}):([01]{3}) "
    rb"act=([01]{2}):([0-9a-f]{2}):([0-9a-f]{5}):([0-9a-f]{5}):([01]{3}) "
    rb"rel=([01]{2}):([0-9a-f]{2}):([0-9a-f]{5}):([0-9a-f]{5}):([01]{3}) "
    rb"reprot=([0-9a-f]{5}):([0-9a-f]{5}) "
    rb"r=([01]{2}):([0-9a-f]{2}):([01]{3}) post=([01]{2}):([0-9a-f]{2}) "
    rb"bus=([0-9a-f]{5}):([0-9a-f]{5}) rst=([01]):([01])",
    frame)
require(match, "fields")
(values) = match.groups()
(status, spm, ctl, bus0, bus1, ccif, rst, v18, wmt0, wmt1, prof,
 xo_mod, xo_hi, r0, r1, r2, r3, r4, r5, pstatus, pspm, dev, gate, prst,
 pvcn, pwifi, preg, volt, en, pv18, mods, src, sblk, ssent,
 lpre, lprectl, lprebus0, lprebus1, mid0, mid1,
 vpre, von, vfinal, lpulse, pwrbits, pwrctl, pwrp, pwra, pwrv,
 actbits, actctl, actp, acta, actv,
 relbits, relctl, relp, rela, relv, rep, repa,
 r0s, r0c, rv, post0, postc, postp, posta, prst0, prst1) = values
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
        lpre == b"00" and lprectl == b"12" and lprebus0 == b"00000" and
        lprebus1 == b"50000" and mid0 == b"56000" and mid1 == b"56000" and
        vpre == b"000" and von == b"111" and vfinal == b"000" and
        lpulse == b"11" and pwrbits == b"11" and pwrctl == b"1e" and
        pwrp == b"56000" and pwra == b"56000" and pwrv == b"111" and
        actbits == b"11" and actctl == b"0d" and
        actp == b"56000" and acta == b"56000" and actv == b"111" and
        relbits == b"11" and relctl == b"0d" and relp == b"00000" and
        rela == b"00000" and relv == b"111" and rep == b"56000" and
        repa == b"56000" and
        r0s == b"00" and r0c == b"12" and rv == b"111" and
        post0 == b"00" and postc == b"12" and postp == b"00000" and
        posta == b"50000" and prst0 == b"1" and prst1 == b"1", "state")
print("V396_LIVE_OK vcn=%s prof=%s v18=%s spm=%s:%s bus=%s:%s ccif=%s "
      "rst=%s prov=%s dev=%s gate=%s preg=%s volt=%s en=%s mods=%s "
      "sspm=present:%s:%s:%s load=ok pre=%s:%s bus=%s:%s mid=%s:%s "
      "v18=%s:%s:%s pulse=%s pwr=%s:%s:%s:%s:%s act=%s:%s:%s:%s:%s "
      "rel=%s:%s:%s:%s:%s reprot=%s:%s r=%s:%s:%s "
      "post=%s:%s bus=%s:%s rst=%s:%s" % (
          status.decode(), prof.decode(), v18.decode(), spm.decode(),
          ctl.decode(), bus0.decode(), bus1.decode(), ccif.decode(),
          rst.decode(), pstatus.decode(), dev.decode(), gate.decode(),
          preg.decode(), volt.decode(), en.decode(), mods.decode(),
          src.decode(), sblk.decode(), ssent.decode(),
          lpre.decode(), lprectl.decode(), lprebus0.decode(),
          lprebus1.decode(), mid0.decode(), mid1.decode(),
          vpre.decode(), von.decode(), vfinal.decode(), lpulse.decode(),
          pwrbits.decode(), pwrctl.decode(), pwrp.decode(), pwra.decode(),
          pwrv.decode(), actbits.decode(), actctl.decode(), actp.decode(),
          acta.decode(), actv.decode(),
          relbits.decode(), relctl.decode(), relp.decode(), rela.decode(),
          relv.decode(), rep.decode(), repa.decode(),
          r0s.decode(), r0c.decode(), rv.decode(),
          post0.decode(), postc.decode(), postp.decode(), posta.decode(),
          prst0.decode(), prst1.decode()))
