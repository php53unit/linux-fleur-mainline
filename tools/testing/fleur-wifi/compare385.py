"""Проверка кадров v385 с замером ACK при включённом домене CONN."""
from hashlib import sha256
from pathlib import Path
from lk355 import require
from receive345 import valid

frames = [line for line in Path("B.log").read_bytes().splitlines() if line.startswith(b"MIEL385 ")]
tail = (b" post=00:12 bus=00000:50000~00000:50000 rst=1:1 v18=off:off")
on_clear = b" on=11:00000:00000"
on_stuck = b" on=11:00000:50000"
expected = [
    b"conn=unavailable",
    b"conn=ok pre=00:12 pulse=11 mid=56000:56000" + on_clear + tail,
    b"conn=ok pre=00:12 pulse=11 mid=56000:56000" + on_stuck + tail,
    b"conn=prot-timeout pre=00:12 pulse=00 mid=56000:50000 "
    b"on=00:00000:00000" + tail,
    b"conn=pulse-timeout pre=00:12 pulse=00 mid=56000:56000 "
    b"on=00:00000:00000" + tail,
    b"conn=pulse-timeout pre=00:12 pulse=10 mid=56000:56000 "
    b"on=00:00000:00000" + tail,
    b"conn=restore-timeout pre=00:12 pulse=11 mid=56000:56000" + on_clear +
    b" post=11:12 bus=00000:50000~00000:00000 rst=1:1 v18=off:off",
    b"conn=clear-on-timeout pre=00:12 pulse=11 mid=56000:56000 "
    b"on=11:56000:56000" + tail,
    b"conn=reprotect-timeout pre=00:12 pulse=11 mid=56000:56000" + on_clear + tail,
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
Path("received385.txt").write_bytes(frames[1] + b"\n")
print("V385_FIELDS_OK frames=17")
