"""Проверка кадров v391 привязки поставщика VCN18 без включения."""
from hashlib import sha256
from pathlib import Path
from lk355 import require
from receive345 import valid

frames = [line for line in Path("B.log").read_bytes().splitlines() if line.startswith(b"MIEL391 ")]
vcn = b"vcn=unavailable "
load0 = b" mods=0000"
load1 = b" mods=0001"
expected = [
    vcn + b"prov=unavailable" + load0,
    vcn + b"prov=ok spm=0 dev=11 gate=1fff rst=0 vcn=1 wifi=1 reg=1 volt=1800000 en=0 v18=000" + load1,
    vcn + b"prov=fail spm=0 dev=11 gate=1fff rst=0 vcn=0 wifi=1 reg=0 volt=0 en=0 v18=000" + load1,
    vcn + b"prov=fail spm=0 dev=11 gate=1fff rst=0 vcn=1 wifi=0 reg=0 volt=0 en=0 v18=000" + load1,
    vcn + b"prov=fail spm=0 dev=11 gate=1fff rst=0 vcn=1 wifi=1 reg=0 volt=0 en=0 v18=000" + load1,
    vcn + b"prov=fail spm=0 dev=11 gate=1fff rst=0 vcn=1 wifi=1 reg=1 volt=1700000 en=0 v18=000" + load1,
    vcn + b"prov=fail spm=0 dev=11 gate=1fff rst=0 vcn=1 wifi=1 reg=1 volt=1800000 en=1 v18=000" + load1,
    vcn + b"prov=blocked:pmic" + load1,
    vcn + b"prov=blocked:v18" + load1,
    vcn + b"prov=blocked:board" + load1,
    vcn + b"prov=blocked:node" + load1,
    vcn + b"prov=blocked:spm" + load1,
]
for frame, state in zip(frames, expected, strict=True):
    require(valid(frame) and len(frame) < 1024, "frame")
    body = frame.partition(b" sha256=")[0]
    require(body.endswith(b" " + state), state)
    if state.endswith(b"prov=ok spm=0 dev=11 gate=1fff rst=0 vcn=1 wifi=1 reg=1 volt=1800000 en=0 v18=000"):
        require(b"control31=match " in body, "control")
        for bad in (body.replace(b"prov=ok spm=0", b"prov=okx spm=0"),
                    body.replace(b"volt=1800000", b"volt=1800000x"),
                    body.replace(b"en=0 v18=000", b"en=0 v18=00"),
                    body.partition(b" vcn=unavailable ")[0]):
            require(not valid(bad + b" sha256=" + sha256(bad).hexdigest().encode()), "bad")
Path("received391.txt").write_bytes(frames[1] + b"\n")
print("V391_FIELDS_OK frames=12")
