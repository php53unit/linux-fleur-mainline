"""Проверка кадров v405: ключ SPM с читаемой частью и EMI-патчами."""
from hashlib import sha256
from pathlib import Path
from lk355 import require
from receive345 import valid

frames = [line for line in Path("B.log").read_bytes().splitlines() if line.startswith(b"MIEL405 ")]
base = b"vcn=unavailable prov=unavailable mods=0000 sspm=missing:0:0:0 "


def tail(pre=b"00:12", bus=b"00000:50000", mid=b"56000:56000",
         v18=b"000:111:000", v33=b"0:7:0", v28=b"0:7:0",
         raw33=b"0000:0000:0000:0001:0000:0300",
         raw28=b"0000:0000:0001:0000",
         pulse=b"11", pwr=b"11:1e:56000:56000:111",
         act=b"11:0d:56000:56000:111", rel=b"11:0d:00000:00000:111",
         reprot=b"56000:56000", key=b"0b150001", keyf=b"0b150001",
         keyr=b"0b160001:0b160001:ffffffff:1", ccu=b"10000001",
         pin=b"00000000:00000000:0000000",
         chip=b"100b0000:2:8a00:8a00", cfg=b"7ff",
         adie=b"6631", rf=b"20", aux=b"0:0:00", emi=b"0", wc=b"0",
         mcu=b"00000000:00001d1e:01:0:1", rest=b"00:12", rest_v18=b"111",
         post=b"00:12", post_bus=b"00000:50000", rst=b"1:1"):
    return (b" pre=" + pre + b" bus=" + bus + b" mid=" + mid +
            b" v18=" + v18 + b" v33=" + v33 + b" v28=" + v28 +
            b" raw33=" + raw33 + b" raw28=" + raw28 +
            b" pulse=" + pulse + b" pwr=" + pwr + b" act=" + act +
            b" rel=" + rel + b" reprot=" + reprot +
            b" key=" + key + b" keyf=" + keyf + b" keyr=" + keyr +
            b" ccu=" + ccu + b" pin=" + pin +
            b" chip=" + chip + b" cfg=" + cfg + b" adie=" + adie +
            b" rf=" + rf + b" aux=" + aux + b" emi=" + emi + b" wc=" + wc + b" mcu=" + mcu +
            b" r=" + rest + b":" + rest_v18 +
            b" post=" + post + b" bus=" + post_bus + b" rst=" + rst)


ok = b"load=ok" + tail(emi=b"f")
zero = b"000:000:000"
zrail = b"0:0:0"
zmcu = b"00000000:00000000:00:-1:-1"
zchip = b"00000000:0:0000:0000"
ztail = tail(v18=zero, v33=zrail, v28=zrail, pulse=b"00",
             pwr=b"00:00:00000:00000:000", act=b"00:00:00000:00000:000",
             rel=b"00:00:00000:00000:000", reprot=b"00000:00000",
             chip=zchip, cfg=b"000", adie=b"0000", rf=b"00", mcu=zmcu,
             keyr=b"00000000:00000000:ffffffff:0",
             rest=b"00:00", rest_v18=b"000")
r55tail = tail(v33=zrail, v28=zrail, pulse=b"00",
               pwr=b"00:00:00000:00000:000", act=b"00:00:00000:00000:000",
               rel=b"00:00:00000:00000:000", reprot=b"00000:00000",
               chip=zchip, cfg=b"000", adie=b"0000", rf=b"00", mcu=zmcu,
               keyr=b"00000000:00000000:ffffffff:0",
               rest=b"00:00", rest_v18=b"000")
r57tail = tail(v28=zrail, pulse=b"00",
               pwr=b"00:00:00000:00000:000", act=b"00:00:00000:00000:000",
               rel=b"00:00:00000:00000:000", reprot=b"00000:00000",
               chip=zchip, cfg=b"000", adie=b"0000", rf=b"00", mcu=zmcu,
               keyr=b"00000000:00000000:ffffffff:0",
               rest=b"00:00", rest_v18=b"000")
pin_tail = tail(v18=b"000:111:000", pulse=b"00",
                pwr=b"00:00:00000:00000:000",
                act=b"00:00:00000:00000:000",
                rel=b"00:00:00000:00000:000",
                reprot=b"00000:00000", chip=zchip, cfg=b"000",
                adie=b"0000", rf=b"00", mcu=zmcu,
                keyr=b"00000000:00000000:ffffffff:0",
                rest=b"00:00", rest_v18=b"000")
ptail = tail(v18=b"000:111:000", pulse=b"00",
             pwr=b"00:00:00000:00000:000",
             act=b"00:00:00000:00000:000",
             rel=b"00:00:00000:00000:000",
             reprot=b"00000:00000", chip=zchip, cfg=b"000",
             adie=b"0000", rf=b"00", mcu=zmcu)
ptail2 = ptail.replace(b" pulse=00 ", b" pulse=10 ")
pwr_tail = tail(act=b"00:00:00000:00000:000",
                rel=b"00:00:00000:00000:000", reprot=b"00000:00000",
                chip=zchip, cfg=b"000", adie=b"0000", rf=b"00", mcu=zmcu)
act_tail = tail(rel=b"00:00:00000:00000:000", reprot=b"00000:00000",
                chip=zchip, cfg=b"000", adie=b"0000", rf=b"00", mcu=zmcu)
ccu_tail = tail(reprot=b"56000:56000", chip=zchip, cfg=b"000",
                adie=b"0000", rf=b"00", mcu=zmcu)
rail60_tail = tail(reprot=b"56000:56000", chip=zchip, cfg=b"000",
                   adie=b"0000", rf=b"00", mcu=zmcu)
expected = [b"load=unavailable", ok] + [
    b"load=blocked:" + reason for reason in (
        b"board", b"slot", b"mode", b"key", b"power", b"ctl", b"prot",
        b"rst", b"v18", b"ccif", b"prov",
    )
] + [
    b"load=v18-on-fail" + ztail,
    b"load=v18-verify-fail" + ztail,
    b"load=pulse-timeout" + ptail,
    b"load=pulse-timeout" + ptail2,
    b"load=pwr-fail" + pwr_tail,
    b"load=act-fail" + act_tail,
    b"load=restore-timeout" + tail(v18=b"000:111:111", v33=b"0:7:7",
                                    v28=b"0:7:7", keyf=b"0b160001",
                                    emi=b"f", rest=b"01:12",
                                    rest_v18=b"000", post=b"01:12",
                                    post_bus=b"56000:56000"),
    b"load=v18-off-fail" + tail(v18=b"000:111:111", emi=b"f"),
    b"load=rel-fail" + tail(rel=b"11:0d:00000:40000:111", chip=zchip,
                            cfg=b"000", adie=b"0000", rf=b"00", mcu=zmcu),
    b"load=clear-on-timeout" + tail(rel=b"11:0d:56000:56000:111",
                                    chip=zchip, cfg=b"000", adie=b"0000",
                                    rf=b"00", mcu=zmcu),
    b"load=reprotect-timeout" + tail(reprot=b"00000:00000", emi=b"f"),
    b"load=verify-fail" + tail(post_bus=b"56000:56000", emi=b"f"),
    b"load=mcu-pre-fail" + tail(mcu=b"ffffffff:00000000:00:-1:-1", emi=b"f"),
    b"load=mcu-deassert-fail" + tail(mcu=b"00000000:00000000:00:1:1", emi=b"f"),
    b"load=mcu-timeout" + tail(mcu=b"00000000:00000000:42:0:1", emi=b"f"),
    b"load=mcu-fault" + tail(mcu=b"00000000:deadfeed:01:0:1", emi=b"f"),
    b"load=mcu-assert-fail" + tail(v18=b"000:111:111", v33=b"0:7:7",
                                   v28=b"0:7:7", reprot=b"00000:00000",
                                   keyf=b"0b160001", emi=b"f",
                                   mcu=b"00000000:00001d1e:01:0:0",
                                   rest=b"00:00", rest_v18=b"000",
                                   post=b"11:0d", post_bus=b"00000:00000",
                                   rst=b"1:0"),
    b"load=pin-fail" + pin_tail,
    b"load=ccu-fail" + ccu_tail,
    b"load=chip-fail" + tail(reprot=b"56000:56000",
                             chip=b"00000000:2:8a00:8a00",
                             cfg=b"000", adie=b"0000", rf=b"00", mcu=zmcu),
    b"load=chip-fail" + tail(reprot=b"56000:56000",
                             chip=b"100b0000:1:8a00:8a00",
                             cfg=b"000", adie=b"0000", rf=b"00", mcu=zmcu),
]
for i in range(10):
    expected.append(b"load=cfg-fail" + tail(reprot=b"56000:56000",
                                             cfg=(b"%03x" % ((1 << i) - 1)),
                                             adie=b"0000", rf=b"00", mcu=zmcu))
expected += [
    b"load=cfg-restore-fail" + tail(emi=b"f"),
    b"load=ccu-restore-fail" + tail(emi=b"f"),
    b"load=pin-restore-fail" + tail(emi=b"f"),
    b"load=fw-load-fail" + tail(adie=b"6635", cfg=b"3ff", mcu=zmcu),
    b"load=adie-fail" + tail(reprot=b"56000:56000", cfg=b"3ff",
                             adie=b"0000", rf=b"01", mcu=zmcu),
    b"load=adie-fail" + tail(reprot=b"56000:56000", cfg=b"3ff",
                             adie=b"0000", rf=b"00", mcu=zmcu),
    b"load=adie-fail" + tail(reprot=b"56000:56000", cfg=b"3ff",
                             adie=b"6635", rf=b"20", mcu=zmcu),
    b"load=adie-fail" + tail(reprot=b"56000:56000", cfg=b"3ff",
                             adie=b"1234", rf=b"20", mcu=zmcu),
    b"load=rf-restore-fail" + tail(v18=b"000:111:111", v33=b"0:7:7",
                                   v28=b"0:7:7", reprot=b"00000:00000",
                                   keyf=b"0b160001",
                                   cfg=b"3ff", adie=b"6631", rf=b"20",
                                   mcu=zmcu, rest=b"00:00", rest_v18=b"000",
                                   post=b"11:0d", post_bus=b"00000:00000",
                                   rst=b"1:1"),
    b"load=cfg-fail" + tail(reprot=b"56000:56000", cfg=b"3ff",
                            emi=b"f", adie=b"6631", rf=b"20", mcu=zmcu),
    b"load=cfg-restore-fail" + tail(emi=b"f"),
    b"load=adie-fail" + tail(reprot=b"56000:56000", cfg=b"3ff",
                             adie=b"0000", rf=b"00", mcu=zmcu),
    b"load=v33-on-fail" + r55tail,
    b"load=v33-verify-fail" + r55tail,
    b"load=v28-on-fail" + r57tail,
    b"load=v28-verify-fail" + r57tail,
    b"load=rail-verify-fail" + rail60_tail,
    b"load=rail-verify-fail" + tail(mcu=zmcu, emi=b"f"),
    b"load=v28-off-fail" + tail(v18=b"000:111:111", v33=b"0:7:7",
                                v28=b"0:7:7", emi=b"f"),
    b"load=v28-off-fail" + tail(v18=b"000:111:111", v33=b"0:7:7",
                                v28=b"0:7:7", emi=b"f"),
    b"load=v33-off-fail" + tail(v18=b"000:111:111", v33=b"0:7:7",
                                v28=b"0:7:0", emi=b"f"),
    b"load=v33-off-fail" + tail(v18=b"000:111:111", v33=b"0:7:7",
                                v28=b"0:7:0", emi=b"f"),
    b"load=blocked:rails",
    b"load=blocked:rails",
    b"load=blocked:pmic",
    b"load=key-fail" + pin_tail,
    b"load=key-fail" + tail(
        keyr=b"0b170001:0b170001:0b170000:8", v18=b"000:111:000",
        pulse=b"00", pwr=b"00:00:00000:00000:000",
        act=b"00:00:00000:00000:000", rel=b"00:00:00000:00000:000",
        reprot=b"00000:00000", chip=zchip, cfg=b"000", adie=b"0000",
        rf=b"00", mcu=zmcu, rest=b"00:00", rest_v18=b"000"),
    b"load=key-restore-fail" + tail(keyf=b"0b160001", emi=b"f"),
    b"load=key-restore-fail" + tail(keyf=b"0b140001", emi=b"f"),
    b"load=fw-load-fail" + tail(cfg=b"3ff", mcu=zmcu),
    b"load=fw-load-fail" + tail(cfg=b"3ff", mcu=zmcu),
    b"load=emi-fail" + tail(cfg=b"3ff", emi=b"1", mcu=zmcu),
    b"load=emi-fail" + tail(cfg=b"3ff", emi=b"3", mcu=zmcu),
    b"load=ok" + tail(emi=b"f",
                      keyr=b"0b150001:0b160001:ffffffff:3"),
    b"load=key-fail" + pin_tail.replace(
        b"keyr=00000000:00000000:ffffffff:0",
        b"keyr=0b150001:0b150001:0b160000:8"),
    b"load=key-fail" + pin_tail.replace(
        b"keyr=00000000:00000000:ffffffff:0",
        b"keyr=0b150001:0b150001:00000000:8"),
    b"load=key-fail" + pin_tail.replace(
        b"keyr=00000000:00000000:ffffffff:0",
        b"keyr=0b150001:0b150001:00000001:8"),
    b"load=key-fail" + pin_tail.replace(
        b"keyr=00000000:00000000:ffffffff:0",
        b"keyr=0b150001:0b150001:fffffffe:8"),
    b"load=key-fail" + pin_tail.replace(
        b"keyr=00000000:00000000:ffffffff:0",
        b"keyr=0b150001:0b150001:fffffffe:8"),
    b"load=ok" + tail(key=b"00000001", keyf=b"00000001",
                      keyr=b"00000001:00000001:ffffffff:1",
                      emi=b"f"),
]
expected += [b"load=emi-fail" + tail(cfg=b"3ff", mcu=zmcu)] * 2 + [ok]
require(len(frames) == len(expected), "count")
for index, (frame, state) in enumerate(zip(frames, expected, strict=True)):
    require(valid(frame) and len(frame) < 2048, "frame")
    body = frame.partition(b" sha256=")[0]
    mapping = (b"00123:00123:00456:01000" if index == 84 else
               b"00123:07000:00456:01000" if index >= 85 else b"00000:00000:00000:00000")
    if b" wc=" in state:
        state = state.replace(b" wc=", b" emimap=" + mapping + b" wc=")
        require(len(body.split(b" load=", 1)[1]) + 5 < 560, "load length")
    require(body.endswith(b" " + base + state), state)
    if index == 1:
        require(b"emi=snapshot " in body, "snapshot")
        for bad in (body.replace(b"load=ok pre=", b"load=okx pre="),
                    body.replace(b"load=ok pre=00:12", b"load=ok pre=00:1"),
                    body.replace(b"v33=0:7:0", b"v33=0:7"),
                    body.replace(b"v33=0:7:0", b"v33=0:7:0x"),
                    body.replace(b"v28=0:7:0", b"v28=0:7"),
                    body.replace(b"v28=0:7:0", b"v28=0:g:0"),
                    body.replace(b"raw33=0000:0000:0000:0001:0000:0300",
                                 b"raw33=0000:0000:0000:0001:0000:030"),
                    body.replace(b"raw28=0000:0000:0001:0000",
                                 b"raw28=0000:0000:0001:000"),
                    body.replace(b"key=0b150001", b"key=0b15000"),
                    body.replace(b"keyf=0b150001", b"keyf=0b15000"),
                    body.replace(b"keyr=0b160001:0b160001:ffffffff:1",
                                 b"keyr=0b160001:0b160001:ffffffff:"),
                    body.replace(b"keyr=0b160001:0b160001:ffffffff:1",
                                 b"keyr=0b160001:0b160001:fffffff:1"),
                    body.replace(b"ccu=10000001", b"ccu=1000000"),
                    body.replace(b"cfg=7ff", b"cfg=7fg"),
                    body.replace(b"adie=6631", b"adie=663"),
                    body.replace(b"rf=20", b"rf=2"),
                    body.replace(b"aux=0:0:00", b"aux=0:0:0"),
                    body.replace(b"emi=f", b"emi="),
                    body.replace(b"wc=0", b"wc="),
                    body.replace(b"mcu=00000000:00001d1e:01:0:1",
                                 b"mcu=00000000:00001d1e:01:0:"),
                    body.replace(b"mcu=00000000:00001d1e:01:0:1",
                                 b"mcu=00000000:00001d1e:01:0"),
                    body.replace(b"rel=11:0d:00000:00000:111",
                                 b"rel=11:0d:00000:00000:11"),
                    body.replace(b"act=11:0d:", b"act=11:0:"),
                    body.partition(b" load=ok")[0]):
            require(not valid(bad + b" sha256=" + sha256(bad).hexdigest().encode()), "bad")
Path("received405.txt").write_bytes(frames[1] + b"\n")
print("V405_FIELDS_OK frames=%d" % len(frames))
