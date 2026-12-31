"""Проверка кадров v389 с полной матрицей ACK и возвратом защиты CONN."""
from hashlib import sha256
from pathlib import Path
from lk355 import require
from receive345 import valid

frames = [line for line in Path("B.log").read_bytes().splitlines() if line.startswith(b"MIEL389 ")]
head = b" pre=00:12 pulse=11 mid=56000:56000"
tail = b" post=00:12 bus=00000:50000~00000:50000 rst=1:1 v18=off:off"
pre_r = (b"r0=00:12:00000:00000 r1=00:12:00000:00000 "
         b"r2=00:12:00000:00000 r3=00:12:00000:00000")
zero_t = b"t0=00000:00000 t1=00000:00000 t2=00000:00000 t3=00000:00000"
full_t = b"t0=56000:56000 t1=56000:56000 t2=56000:56000 t3=56000:56000"

def samples(a0, a1, a2, a3):
    return (" r0=11:1e:00000:%s r1=11:0e:00000:%s r2=11:0c:00000:%s "
            "r3=11:0d:00000:%s" % (a0, a1, a2, a3)).encode()

normal = samples("50000", "50000", "50000", "50000")
expected = [
    b"conn=unavailable",
    b"conn=reprotect-partial" + head + b" r0=11:1e:00000:50000 "
    b"r1=11:0e:00000:50000 r2=11:0c:00000:40000 r3=11:0d:00000:00000 "
    b"t0=56000:56000 t1=56000:56000 t2=56000:46000 t3=56000:56000" + tail,
    b"conn=ok" + head + samples("50000", "50000", "50000", "00000") +
    b" " + full_t + tail,
    b"conn=ok" + head + samples("50000", "00000", "00000", "00000") +
    b" " + full_t + tail,
    b"conn=ok" + head + samples("50000", "50000", "00000", "00000") +
    b" " + full_t + tail,
    b"conn=ok" + head + normal + b" " + full_t + tail,
    b"conn=ok" + head + samples("00000", "00000", "00000", "00000") +
    b" " + full_t + tail,
    b"conn=prot-timeout pre=00:12 pulse=00 mid=56000:50000 " + pre_r +
    b" " + zero_t + tail,
    b"conn=pulse-timeout pre=00:12 pulse=00 mid=56000:56000 " + pre_r +
    b" " + zero_t + tail,
    b"conn=pulse-timeout pre=00:12 pulse=10 mid=56000:56000 " + pre_r +
    b" " + zero_t + tail,
    b"conn=restore-timeout" + head + normal + b" " + full_t +
    b" post=11:12 bus=00000:50000~00000:50000 rst=1:1 v18=off:off",
    b"conn=clear-on-timeout" + head + b" r0=11:1e:00000:50000 "
    b"r1=00:12:00000:00000 r2=00:12:00000:00000 r3=00:12:00000:00000 "
    b"t0=56000:56000 t1=56000:56000 t2=00000:00000 t3=00000:00000" + tail,
    b"conn=sample-fail" + head + b" r0=11:1e:00000:50000 "
    b"r1=00:0e:00000:50000 r2=00:12:00000:00000 r3=00:12:00000:00000 "
    b"t0=56000:56000 t1=56000:56000 t2=00000:00000 t3=00000:00000" + tail,
    b"conn=reprotect-timeout" + head + b" r0=11:1e:00000:50000 "
    b"r1=11:0e:00000:50000 r2=00:12:00000:00000 r3=00:12:00000:00000 "
    b"t0=56000:56000 t1=56000:50000 t2=00000:00000 t3=00000:00000" + tail,
    b"conn=verify-fail" + head + normal + b" " + full_t +
    b" post=00:12 bus=00000:50000~00000:50000 rst=1:1 v18=off:on",
    b"conn=blocked:v18",
    b"conn=blocked:ctl",
    b"conn=blocked:prot",
    b"conn=blocked:reset",
    b"conn=blocked:key",
    b"conn=blocked:ccif",
    b"conn=blocked:board",
    b"conn=blocked:power",
    b"conn=clear-on-timeout" + head + b" " + pre_r +
    b" t0=56000:56000 t1=00000:00000 t2=00000:00000 t3=00000:00000" + tail,
    b"conn=reprotect-timeout" + head + b" r0=11:1e:00000:50000 "
    b"r1=11:0e:00000:50000 r2=11:0c:00000:50000 r3=00:12:00000:00000 "
    b"t0=56000:56000 t1=56000:56000 t2=56000:56000 t3=56000:00000" + tail,
]
for frame, state in zip(frames, expected, strict=True):
    require(valid(frame) and len(frame) < 1024, "frame")
    body = frame.partition(b" sha256=")[0]
    require(body.endswith(b" " + state), state)
    if state.startswith(b"conn=ok"):
        require(b"control31=match " in body, "control")
        for bad in (body.replace(b"r2=11:0c:00000:", b"r2=11:0c:0000:"),
                    body.replace(b"r3=11:0d:00000:", b"r3=11:0d:0000:"),
                    body.replace(b"t0=56000:56000", b"t0=5600:56000"),
                    body.replace(b"rst=1:1", b"rst=1:2"),
                    body.replace(b"conn=ok", b"conn=okx"),
                    body.partition(b" conn=")[0]):
            require(not valid(bad + b" sha256=" + sha256(bad).hexdigest().encode()), "bad")
Path("received389.txt").write_bytes(frames[1] + b"\n")
print("V389_FIELDS_OK frames=25")
