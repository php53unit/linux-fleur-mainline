"""Проверка кадров v393 управляемого импульса VCN18."""
from hashlib import sha256
from pathlib import Path
from lk355 import require
from receive345 import valid

frames = [line for line in Path("B.log").read_bytes().splitlines() if line.startswith(b"MIEL393 ")]
base = b"vcn=unavailable prov=unavailable mods=0000 sspm=missing:0:0:0 "
ok = (b"pulse=ok pre=000 on=111 off=000 spm=00:12 bus=00000:50000 "
      b"ccif=0 rst=1 v18=000 wmt=5:6 prof=ok")
expected = [
    b"pulse=unavailable",
    ok,
] + [
    b"pulse=blocked:" + reason for reason in (
        b"board", b"slot", b"mode", b"pmic", b"v18", b"prov", b"preflight",
        b"profile", b"domain", b"prot", b"ack", b"ccif", b"reset", b"wmt",
    )
] + [
    b"pulse=fail:on v18=000 ret=-5:0",
    b"pulse=fail:on-verify v18=000 ret=0:0",
    b"pulse=fail:on-hold v18=000 ret=0:0",
    b"pulse=fail:off v18=111 ret=0:-5",
    b"pulse=fail:off-verify v18=111 ret=0:0",
    b"pulse=fail:off-hold v18=111 ret=0:0",
    b"pulse=fail:restore v18=000 ret=0:0",
]
require(len(frames) == len(expected), "count")
for frame, state in zip(frames, expected, strict=True):
    require(valid(frame) and len(frame) < 1024, "frame")
    body = frame.partition(b" sha256=")[0]
    require(body.endswith(b" " + base + state), state)
    if state == ok:
        require(b"emi=snapshot " in body, "snapshot")
        for bad in (body.replace(b"pulse=ok pre=000", b"pulse=okx pre=000"),
                    body.replace(b"pulse=ok pre=000", b"pulse=ok pre=00"),
                    body.replace(b" on=111 ", b" on=1111 "),
                    body.partition(b" pulse=ok")[0]):
            require(not valid(bad + b" sha256=" + sha256(bad).hexdigest().encode()), "bad")
    if state.startswith(b"pulse=fail:off"):
        bad = body.replace(b"v18=111", b"v18=11")
        require(not valid(bad + b" sha256=" + sha256(bad).hexdigest().encode()), "bad fail")
Path("received393.txt").write_bytes(frames[1] + b"\n")
print("V393_FIELDS_OK frames=%d" % len(frames))
