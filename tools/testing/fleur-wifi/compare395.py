"""Проверка кадров v395 снятия изоляции/сброса CONN при VCN18."""
from hashlib import sha256
from pathlib import Path
from lk355 import require
from receive345 import valid

frames = [line for line in Path("B.log").read_bytes().splitlines() if line.startswith(b"MIEL395 ")]
base = b"vcn=unavailable prov=unavailable mods=0000 sspm=missing:0:0:0 "
tail = (b" pre=00:12 bus=00000:50000 mid=56000:56000 v18=000:111:000 "
        b"pulse=11 pwr=11:1e:56000:56000:111 act=11:0d:56000:56000:111 "
        b"r=00:12:111 post=00:12 bus=00000:50000 rst=1:1")
expected = [b"load=unavailable", b"load=ok" + tail] + [
    b"load=blocked:" + reason for reason in (
        b"board", b"slot", b"mode", b"key", b"power", b"ctl", b"prot",
        b"rst", b"v18", b"ccif", b"prov",
    )
] + [
    b"load=v18-on-fail" + tail.replace(b"v18=000:111:000", b"v18=000:000:000")
        .replace(tail[tail.index(b" pulse="):],
                 b" pulse=00 pwr=00:00:00000:00000:000 act=00:00:00000:00000:000 r=00:00:000 post=00:12 bus=00000:50000 rst=1:1"),
    b"load=v18-verify-fail" + tail.replace(b"v18=000:111:000", b"v18=000:000:000")
        .replace(tail[tail.index(b" pulse="):],
                 b" pulse=00 pwr=00:00:00000:00000:000 act=00:00:00000:00000:000 r=00:00:000 post=00:12 bus=00000:50000 rst=1:1"),
    b"load=pulse-timeout" + tail.replace(
        b" pulse=11 pwr=11:1e:56000:56000:111 act=11:0d:56000:56000:111",
        b" pulse=00 pwr=00:00:00000:00000:000 act=00:00:00000:00000:000"),
    b"load=pulse-timeout" + tail.replace(
        b" pulse=11 pwr=11:1e:56000:56000:111 act=11:0d:56000:56000:111",
        b" pulse=10 pwr=00:00:00000:00000:000 act=00:00:00000:00000:000"),
    b"load=pwr-fail" + tail.replace(
        b" act=11:0d:56000:56000:111", b" act=00:00:00000:00000:000"),
    b"load=act-fail" + tail,
    b"load=restore-timeout" + tail.replace(b"v18=000:111:000", b"v18=000:111:111")
        .replace(b"r=00:12:111", b"r=01:12:000")
        .replace(b"post=00:12 bus=00000:50000", b"post=01:12 bus=56000:56000"),
    b"load=v18-off-fail" + tail.replace(b"v18=000:111:000", b"v18=000:111:111"),
    b"load=verify-fail" + tail.replace(b"post=00:12 bus=00000:50000", b"post=00:12 bus=56000:56000"),
]
require(len(frames) == len(expected), "count")
for frame, state in zip(frames, expected, strict=True):
    require(valid(frame) and len(frame) < 1024, "frame")
    body = frame.partition(b" sha256=")[0]
    require(body.endswith(b" " + base + state), state)
    if state == b"load=ok" + tail:
        require(b"emi=snapshot " in body, "snapshot")
        for bad in (body.replace(b"load=ok pre=", b"load=okx pre="),
                    body.replace(b"load=ok pre=00:12", b"load=ok pre=00:1"),
                    body.replace(b"v18=000:111:000", b"v18=000:111:00"),
                    body.replace(b"act=11:0d:", b"act=11:0:"),
                    body.partition(b" load=ok")[0]):
            require(not valid(bad + b" sha256=" + sha256(bad).hexdigest().encode()), "bad")
Path("received395.txt").write_bytes(frames[1] + b"\n")
print("V395_FIELDS_OK frames=%d" % len(frames))
