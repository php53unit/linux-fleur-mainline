"""Проверка кадров v390 пассивной готовности VCN18."""
from hashlib import sha256
from pathlib import Path
from lk355 import require
from receive345 import valid

frames = [line for line in Path("B.log").read_bytes().splitlines() if line.startswith(b"MIEL390 ")]
head = b"vcn=ok spm=00:12 bus=00000:50000 ccif=0 rst=1 v18=000 wmt=5:6 prof=ok xo=3:0 "
raw = b"raw=0000:0000:0001:0000:0c00:0018"
expected = [
    b"vcn=unavailable",
    head + raw,
    b"vcn=profile-fail spm=00:12 bus=00000:50000 ccif=0 rst=1 v18=000 "
    b"wmt=5:6 prof=bad xo=3:0 raw=0000:0000:0000:0000:0c00:0018",
    b"vcn=profile-fail spm=00:12 bus=00000:50000 ccif=0 rst=1 v18=000 "
    b"wmt=5:6 prof=bad xo=3:0 raw=0000:0000:0001:0002:0c00:0018",
    b"vcn=profile-fail spm=00:12 bus=00000:50000 ccif=0 rst=1 v18=000 "
    b"wmt=5:6 prof=bad xo=3:0 raw=0000:0000:0001:0000:0000:0018",
    b"vcn=view-fail",
    b"vcn=blocked:v18",
    b"vcn=blocked:wmt",
    b"vcn=blocked:reset",
    b"vcn=blocked:key",
    b"vcn=blocked:power",
    b"vcn=blocked:ctl",
    b"vcn=blocked:prot",
    b"vcn=blocked:bus",
    b"vcn=blocked:ccif",
    b"vcn=blocked:pmic",
    b"vcn=blocked:board",
]
for frame, state in zip(frames, expected, strict=True):
    require(valid(frame) and len(frame) < 1024, "frame")
    body = frame.partition(b" sha256=")[0]
    require(body.endswith(b" " + state), state)
    if state.startswith(b"vcn=ok"):
        require(b"control31=match " in body, "control")
        for bad in (body.replace(b"raw=0000:", b"raw=000:"),
                    body.replace(b"rst=1", b"rst=2"),
                    body.replace(b"vcn=ok", b"vcn=okx"),
                    body.partition(b" vcn=")[0]):
            require(not valid(bad + b" sha256=" + sha256(bad).hexdigest().encode()), "bad")
Path("received390.txt").write_bytes(frames[1] + b"\n")
print("V390_FIELDS_OK frames=17")
