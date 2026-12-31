"""Проверка кадров v386 со снятием изоляции/сброса CONN при защите шин."""
from hashlib import sha256
from pathlib import Path
from lk355 import require
from receive345 import valid

frames = [line for line in Path("B.log").read_bytes().splitlines() if line.startswith(b"MIEL386 ")]
tail = (b" post=00:12 bus=00000:50000~00000:50000 rst=1:1 v18=off:off")
act_ok = b" act=11:0d:56000:56000"
expected = [
    b"conn=unavailable",
    b"conn=ok pre=00:12 pulse=11 mid=56000:56000" + act_ok + tail,
    b"conn=act-fail pre=00:12 pulse=11 mid=56000:56000 "
    b"act=00:0d:56000:56000" + tail,
    b"conn=prot-timeout pre=00:12 pulse=00 mid=56000:50000 "
    b"act=00:12:00000:00000" + tail,
    b"conn=pulse-timeout pre=00:12 pulse=00 mid=56000:56000 "
    b"act=00:12:00000:00000" + tail,
    b"conn=pulse-timeout pre=00:12 pulse=10 mid=56000:56000 "
    b"act=00:12:00000:00000" + tail,
    b"conn=restore-timeout pre=00:12 pulse=11 mid=56000:56000" + act_ok +
    b" post=11:12 bus=00000:50000~00000:50000 rst=1:1 v18=off:off",
    b"conn=blocked:v18",
    b"conn=blocked:ctl",
    b"conn=blocked:prot",
    b"conn=blocked:reset",
    b"conn=blocked:key",
    b"conn=blocked:ccif",
    b"conn=blocked:board",
    b"conn=blocked:power",
]
for frame, state in zip(frames, expected, strict=True):
    require(valid(frame) and len(frame) < 512, "frame")
    body = frame.partition(b" sha256=")[0]
    require(body.endswith(b" " + state), state)
    if state.startswith(b"conn=ok"):
        require(b"control31=match " in body, "control")
        for bad in (body.replace(b"pulse=11", b"pulse=12"),
                    body.replace(b"rst=1:1", b"rst=1:2"),
                    body.replace(b"conn=ok", b"conn=okx"),
                    body.partition(b" conn=")[0]):
            require(not valid(bad + b" sha256=" + sha256(bad).hexdigest().encode()), "bad")
Path("received386.txt").write_bytes(frames[1] + b"\n")
print("V386_FIELDS_OK frames=15")
