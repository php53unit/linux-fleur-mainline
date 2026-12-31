"""Проверка кадров из гостя, включая несовпадение запроса и подтверждения."""
from hashlib import sha256
from pathlib import Path
from lk355 import require
from receive345 import valid

frames = [line for line in Path("B.log").read_bytes().splitlines() if line.startswith(b"MIEL381 ")]
expected = [
    b"unavailable",
    b"ok spm=00:12 bus=56000:56000 ccif_gated=1 mcu_reset=1 vcn18=000",
    b"ok spm=11:0d bus=00000:00000 ccif_gated=0 mcu_reset=0 vcn18=111",
    b"ok spm=10:12 bus=56000:16000 ccif_gated=1 mcu_reset=1 vcn18=110",
    b"changed", b"changed", b"unavailable",
]
for frame, state in zip(frames, expected, strict=True):
    require(valid(frame) and len(frame) < 512, "frame")
    body = frame.partition(b" sha256=")[0]
    require(body.endswith(b" passive=" + state), state)
    if state.startswith(b"ok"):
        require(b"control31=match " in body, "control")
        for bad in (body.replace(b"mcu_reset=", b"mcu_reset=2"),
                    body.replace(b"bus=", b"bus=f"), body.partition(b" passive=")[0]):
            require(not valid(bad + b" sha256=" + sha256(bad).hexdigest().encode()), "bad")
Path("received381.txt").write_bytes(frames[1] + b"\n")
print("V381_FIELDS_OK frames=7")
