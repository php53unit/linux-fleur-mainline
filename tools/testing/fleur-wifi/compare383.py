"""Проверка кадров v383 с полными словами и сводкой из них."""
from hashlib import sha256
from pathlib import Path
from lk355 import require
from receive345 import valid

frames = [line for line in Path("B.log").read_bytes().splitlines() if line.startswith(b"MIEL383 ")]
expected = [
    b"unavailable",
    b"ok raw=00000000:00050000:00000000:00040000:00000000:00000000:00000000:00000012 "
    b"mcu_reset=1 vcn18=000",
    b"ok raw=00000000:00000000:00000000:00000000:00000000:00000002:00000002:0000000d "
    b"mcu_reset=0 vcn18=111",
    b"ok raw=0000c006:0000c006:00041800:00001800:01000000:00000002:00000000:00000012 "
    b"mcu_reset=1 vcn18=110",
    b"changed", b"changed", b"unavailable",
]
for frame, state in zip(frames, expected, strict=True):
    require(valid(frame) and len(frame) < 512, "frame")
    body = frame.partition(b" sha256=")[0]
    require(body.endswith(b" passive=" + state), state)
    if state.startswith(b"ok"):
        require(b"control31=match " in body, "control")
        for bad in (body.replace(b"mcu_reset=", b"mcu_reset=2"),
                    body.replace(b"vcn18=", b"vcn18=2"),
                    body.replace(b"raw=", b"raw=f"),
                    body.partition(b" passive=")[0]):
            require(not valid(bad + b" sha256=" + sha256(bad).hexdigest().encode()), "bad")
Path("received383.txt").write_bytes(frames[1] + b"\n")
print("V383_FIELDS_OK frames=7")
