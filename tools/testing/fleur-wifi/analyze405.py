"""Проверка аппаратного кадра v405: ключ SPM, EMI-патчи и сброс MCU."""
from pathlib import Path
import re
import sys

from lk355 import require
from receive345 import valid

frame = Path(sys.argv[1]).read_bytes().strip()
require(frame.startswith(b"MIEL405 ") and valid(frame), "frame")
mapping = re.search(rb" emimap=([0-9a-f]{5}(?::[0-9a-f]{5}){3}) ", frame)
require(mapping, "emimap")
print("emimap=" + mapping[1].decode())
frame = frame.replace(mapping[0], b" ")
vcn = re.search(
    rb" vcn=(\w+(?:-\w+)?) spm=([01]{2}):([0-9a-f]{2}) "
    rb"bus=([0-9a-f]{5}):([0-9a-f]{5}) ccif=([01]) rst=([01]) "
    rb"v18=([01]{3}) wmt=([0-9]{1,3}):([0-9]{1,3}) prof=(ok|bad) "
    rb"xo=([0-3]):([0-9]{1,4}) "
    rb"raw=([0-9a-f]{4}):([0-9a-f]{4}):([0-9a-f]{4}):([0-9a-f]{4}):"
    rb"([0-9a-f]{4}):([0-9a-f]{4})", frame)
require(vcn, "vcn")
(vstatus, spm, ctl, bus0, bus1, ccif, rst, v18, wmt0, wmt1, prof,
 xo_mod, xo_hi, r0, r1, r2, r3, r4, r5) = vcn.groups()
require(vstatus == b"ok" and spm == b"00" and ctl == b"12" and
        bus0 == b"00000" and bus1 == b"50000" and ccif == b"0" and
        rst == b"1" and v18 == b"000" and wmt0 == b"5" and wmt1 == b"6" and
        prof == b"ok" and xo_mod == b"3" and xo_hi == b"630" and
        (r0, r1, r2, r3, r4, r5) ==
        (b"0000", b"0000", b"0001", b"0000", b"0c00", b"4edd"), "vcn state")
prov = re.search(
    rb" prov=(\w+) spm=(-?[0-9]+) dev=([01]{2}) gate=([0-9a-f]{4}) "
    rb"rst=(-?[0-9]+) vcn=([01]) wifi=([01]) reg=([01]) "
    rb"volt=(-?[0-9]+) en=(-?[0-9]+) v18=([01]{3}) mods=([01]{4}) "
    rb"sspm=present:(-?[0-9]+):([0-9]+):([0-9]+)", frame)
require(prov, "prov")
(pstatus, pspm, dev, gate, prst, pvcn, pwifi, preg, volt, en, pv18,
 mods, src, sblk, ssent) = prov.groups()
require(pstatus == b"ok" and pspm == b"0" and dev == b"11" and
        gate == b"1fff" and prst == b"0" and pvcn == b"1" and
        pwifi == b"1" and preg == b"1" and volt == b"1800000" and
        en == b"0" and pv18 == b"000" and mods == b"1111" and
        src == b"-61" and sblk == b"0" and ssent == b"0", "prov state")
load = re.search(
    rb" load=(ok|emi-fail|mcu-timeout|v33-on-fail|v33-verify-fail|v28-on-fail|"
    rb"v28-verify-fail|rail-verify-fail|v28-off-fail|v33-off-fail) "
    rb"pre=([01]{2}):([0-9a-f]{2}) "
    rb"bus=([0-9a-f]{5}):([0-9a-f]{5}) "
    rb"mid=([0-9a-f]{5}):([0-9a-f]{5}) "
    rb"v18=([01]{3}):([01]{3}):([01]{3}) "
    rb"v33=([0-9a-f]):([0-9a-f]):([0-9a-f]) "
    rb"v28=([0-9a-f]):([0-9a-f]):([0-9a-f]) "
    rb"raw33=([0-9a-f]{4}):([0-9a-f]{4}):([0-9a-f]{4}):"
    rb"([0-9a-f]{4}):([0-9a-f]{4}):([0-9a-f]{4}) "
    rb"raw28=([0-9a-f]{4}):([0-9a-f]{4}):([0-9a-f]{4}):([0-9a-f]{4}) "
    rb"pulse=([01]{2}) "
    rb"pwr=([01]{2}):([0-9a-f]{2}):([0-9a-f]{5}):([0-9a-f]{5}):([01]{3}) "
    rb"act=([01]{2}):([0-9a-f]{2}):([0-9a-f]{5}):([0-9a-f]{5}):([01]{3}) "
    rb"rel=([01]{2}):([0-9a-f]{2}):([0-9a-f]{5}):([0-9a-f]{5}):([01]{3}) "
    rb"reprot=([0-9a-f]{5}):([0-9a-f]{5}) "
    rb"key=([0-9a-f]{8}) keyf=([0-9a-f]{8}) "
    rb"keyr=([0-9a-f]{8}):([0-9a-f]{8}):([0-9a-f]{8}):([0-9]{1,2}) "
    rb"ccu=([0-9a-f]{8}) "
    rb"pin=([0-9a-f]{8}):([0-9a-f]{8}):([0-9a-f]{7}) "
    rb"chip=([0-9a-f]{8}):([0-9a-f]):([0-9a-f]{4}):([0-9a-f]{4}) "
    rb"cfg=([0-9a-f]{3}) adie=([0-9a-f]{4}) rf=([0-9a-f]{2}) "
    rb"aux=([0-9a-f]):([0-9a-f]):([0-9a-f]{2}) "
    rb"emi=([0-9a-f]) wc=([0-9a-f]) "
    rb"mcu=([0-9a-f]{8}):([0-9a-f]{8}):([0-9]{2}):(-?[0-9]+):(-?[0-9]+) "
    rb"r=([01]{2}):([0-9a-f]{2}):([01]{3}) post=([01]{2}):([0-9a-f]{2}) "
    rb"bus=([0-9a-f]{5}):([0-9a-f]{5}) rst=([01]):([01])", frame)
require(load, "load")
(lstatus, pre, prectl, prebus0, prebus1, mid0, mid1, vpre, von, vfinal,
 v33p, v33o, v33f, v28p, v28o, v28f,
 r33_0, r33_1, r33_2, r33_3, r33_4, r33_5,
 r28_0, r28_1, r28_2, r28_3,
 lpulse, pwrbits, pwrctl, pwrp, pwra, pwrv, actbits, actctl, actp, acta,
 actv, relbits, relctl, relp, rela, relv, rep, repa, key, keyf,
 keyr_first, keyr_last, keyr_probe, keyr_polls, ccu, pin24,
 pin23, io, chipver, chipcfg, chiphw, chipfw, cfg, adie, rf, aux28,
 aux33, auxvs2, emi, wc, mcupre, mcupost, mcupolls, mcurd, mcurar, r0s, r0c, rv,
 post0, postc, postp, posta, prst0, prst1) = load.groups()
require(pre == b"00" and prectl == b"12" and prebus0 == b"00000" and
        prebus1 == b"50000" and mid0 == b"56000" and mid1 == b"56000" and
        vpre == b"000" and von == b"111" and vfinal == b"000" and
        (v33p, v33o, v33f) == (b"0", b"7", b"0") and
        (v28p, v28o, v28f) == (b"0", b"7", b"0") and
        (r33_0, r33_1, r33_2, r33_3, r33_4, r33_5) ==
        (b"0000", b"0000", b"0000", b"0001", b"0000", b"0300") and
        (r28_0, r28_1, r28_2, r28_3) ==
        (b"0000", b"0000", b"0001", b"0000") and
        lpulse == b"11" and pwrbits == b"11" and pwrctl == b"1e" and
        pwrp == b"56000" and pwra == b"56000" and pwrv == b"111" and
        actbits == b"11" and actctl == b"0d" and actp == b"56000" and
        acta == b"56000" and actv == b"111" and relbits == b"11" and
        relctl == b"0d" and relp == b"00000" and rela == b"00000" and
        relv == b"111" and rep == b"56000" and repa == b"56000" and
        key == b"00000001" and keyf == b"00000001" and
        keyr_first == key and keyr_last == key and
        keyr_probe == b"ffffffff" and keyr_polls == b"1" and
        emi == b"f" and wc == b"0" and
        (chipver, chipcfg, chiphw, chipfw) ==
        (b"100b0000", b"2", b"8a00", b"8a00") and
        cfg == b"7ff" and adie == b"6631" and rf == b"21" and
        (aux28, aux33, auxvs2) == (b"0", b"0", b"44") and
        ((lstatus == b"ok" and mcupost == b"00001d1e" and
          1 <= int(mcupolls) <= 42) or
         (lstatus == b"mcu-timeout" and mcupost == b"00000000" and
          mcupolls == b"42")) and mcurd == b"0" and mcurar == b"1" and
        r0s == b"00" and r0c == b"12" and rv == b"111" and
        post0 == b"00" and postc == b"12" and postp == b"00000" and
        posta == b"50000" and prst0 == b"1" and prst1 == b"1",
        "load state")
print("V405_LIVE_OK vcn=%s prof=%s v18=%s spm=%s:%s bus=%s:%s ccif=%s "
      "rst=%s prov=%s dev=%s gate=%s preg=%s volt=%s en=%s mods=%s "
      "sspm=present:%s:%s:%s load=%s pre=%s:%s bus=%s:%s mid=%s:%s "
      "v18=%s:%s:%s v33=%s:%s:%s v28=%s:%s:%s "
      "raw33=%s:%s:%s:%s:%s:%s raw28=%s:%s:%s:%s "
      "pulse=%s pwr=%s:%s:%s:%s:%s "
      "act=%s:%s:%s:%s:%s rel=%s:%s:%s:%s:%s reprot=%s:%s key=%s keyf=%s "
      "keyr=%s:%s:%s:%s ccu=%s "
      "pin=%s:%s:%s chip=%s:%s:%s:%s cfg=%s adie=%s rf=%s aux=%s:%s:%s emi=%s wc=%s "
      "mcu=%s:%s:%s:%s:%s r=%s:%s:%s post=%s:%s bus=%s:%s rst=%s:%s" % (
          vstatus.decode(), prof.decode(), v18.decode(), spm.decode(),
          ctl.decode(), bus0.decode(), bus1.decode(), ccif.decode(),
          rst.decode(), pstatus.decode(), dev.decode(), gate.decode(),
          preg.decode(), volt.decode(), en.decode(), mods.decode(),
          src.decode(), sblk.decode(), ssent.decode(), lstatus.decode(),
          pre.decode(), prectl.decode(), prebus0.decode(), prebus1.decode(),
          mid0.decode(), mid1.decode(), vpre.decode(), von.decode(),
          vfinal.decode(), v33p.decode(), v33o.decode(), v33f.decode(),
          v28p.decode(), v28o.decode(), v28f.decode(),
          r33_0.decode(), r33_1.decode(), r33_2.decode(), r33_3.decode(),
          r33_4.decode(), r33_5.decode(),
          r28_0.decode(), r28_1.decode(), r28_2.decode(), r28_3.decode(),
          lpulse.decode(),
          pwrbits.decode(), pwrctl.decode(), pwrp.decode(), pwra.decode(),
          pwrv.decode(), actbits.decode(), actctl.decode(), actp.decode(),
          acta.decode(), actv.decode(), relbits.decode(), relctl.decode(),
          relp.decode(), rela.decode(), relv.decode(), rep.decode(),
          repa.decode(), key.decode(), keyf.decode(),
          keyr_first.decode(), keyr_last.decode(), keyr_probe.decode(),
          keyr_polls.decode(), ccu.decode(), pin24.decode(),
          pin23.decode(), io.decode(), chipver.decode(), chipcfg.decode(),
          chiphw.decode(), chipfw.decode(), cfg.decode(), adie.decode(),
          rf.decode(), aux28.decode(), aux33.decode(), auxvs2.decode(),
          emi.decode(), wc.decode(), mcupre.decode(), mcupost.decode(), mcupolls.decode(),
          mcurd.decode(), mcurar.decode(), r0s.decode(), r0c.decode(),
          rv.decode(), post0.decode(), postc.decode(), postp.decode(),
          posta.decode(), prst0.decode(), prst1.decode()))
