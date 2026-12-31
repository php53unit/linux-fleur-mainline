"""Проверка кадров v392 с реальными модулями SSPM."""
from hashlib import sha256
from pathlib import Path
from lk355 import require
from receive345 import valid

frames = [line for line in Path("B.log").read_bytes().splitlines() if line.startswith(b"MIEL392 ")]
state = b" vcn=unavailable prov=unavailable mods=0000 sspm=missing:0:0:0"
require(len(frames) == 2, "count")
for frame in frames:
    require(valid(frame) and len(frame) < 1024, "frame")
    body = frame.partition(b" sha256=")[0]
    require(body.endswith(state), state)
require(b"emi=snapshot " in frames[1], "snapshot")
bad = frames[1].partition(b" sha256=")[0].replace(b"sspm=missing:0:0:0", b"sspm=missing:0:0")
require(not valid(bad + b" sha256=" + sha256(bad).hexdigest().encode()), "bad")
Path("received392.txt").write_bytes(frames[1] + b"\n")
print("V392_FIELDS_OK frames=2")
