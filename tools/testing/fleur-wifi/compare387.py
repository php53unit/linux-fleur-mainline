"""Проверка кадров v387 со снятием защиты шин при активном домене CONN."""
from hashlib import sha256
from pathlib import Path
from lk355 import require
from receive345 import valid

frames = [line for line in Path("B.log").read_bytes().splitlines() if line.startswith(b"MIEL387 ")]
head = b" pre=00:12 pulse=11 mid=56000:56000 act=11:0d:56000:56000 "
tail = b" post=00:12 bus=00000:50000~00000:50000 rst=1:1 v18=off:off"
expected = [
    b"conn=unavailable",
    b"conn=ok" + head + b"rel=11:0d:00000:00000" + tail,
    b"conn=ok" + head + b"rel=11:0d:00000:50000" + tail,
    b"conn=prot-timeout pre=00:12 pulse=00 mid=56000:50000 "
    b"act=00:12:00000:00000 rel=00:12:00000:00000" + tail,
    b"conn=pulse-timeout pre=00:12 pulse=00 mid=56000:56000 "
    b"act=00:12:00000:00000 rel=00:12:00000:00000" + tail,
    b"conn=pulse-timeout pre=00:12 pulse=10 mid=56000:56000 "
    b"act=00:12:00000:00000 rel=00:12:00000:00000" + tail,
    b"conn=restore-timeout" + head + b"rel=11:0d:00000:00000 "
    b"post=11:12 bus=00000:50000~00000:00000 rst=1:1 v18=off:off",
    b"conn=clear-on-timeout" + head + b"rel=11:0d:56000:56000" + tail,
    b"conn=reprotect-timeout" + head + b"rel=11:0d:00000:00000" + tail,
    b"conn=rel-fail pre=00:12 pulse=11 mid=56000:56000 "
    b"act=11:0d:56000:56000 rel=00:0d:00000:50000" + tail,
    b"conn=verify-fail" + head + b"rel=11:0d:00000:00000 "
    b"post=00:12 bus=00000:50000~00000:50000 rst=1:1 v18=off:on",
    b"conn=blocked:v18",
    b"conn=blocked:ctl",
    b"conn=blocked:prot",
    b"conn=blocked:reset",
    b"conn=blocked:key",
    b"conn=blocked:ccif",
    b"conn=blocked:board",
    b"conn=blocked:power",
    b"conn=act-fail pre=00:12 pulse=11 mid=56000:56000 "
    b"act=00:0d:56000:56000 rel=00:12:00000:00000 post=00:12 "
    b"bus=00000:50000~00000:50000 rst=1:1 v18=off:off",
]
for frame, state in zip(frames, expected, strict=True):
    require(valid(frame) and len(frame) < 1024, "frame")
    body = frame.partition(b" sha256=")[0]
    require(body.endswith(b" " + state), state)
    if state.startswith(b"conn=ok"):
        require(b"control31=match " in body, "control")
        for bad in (body.replace(b"pulse=11", b"pulse=12"),
                    body.replace(b"rel=11:0d:00000:", b"rel=11:0d:0000:"),
                    body.replace(b"rst=1:1", b"rst=1:2"),
                    body.replace(b"conn=ok", b"conn=okx"),
                    body.partition(b" conn=")[0]):
            require(not valid(bad + b" sha256=" + sha256(bad).hexdigest().encode()), "bad")
Path("received387.txt").write_bytes(frames[1] + b"\n")
print("V387_FIELDS_OK frames=20")
