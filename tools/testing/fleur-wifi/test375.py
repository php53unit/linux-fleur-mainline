"""Снимок до изменения LENGTH должен целиком доходить до приёмника."""
from hashlib import sha256
from pathlib import Path

from receive345 import valid

blocked, frame = [x for x in Path("wdt375.log").read_bytes().splitlines() if valid(x)]
pair = b" wdt_mode=00000001 wdt_length=12345678"
assert b"stop=board-or-resources" in blocked and b"emi=snapshot" in frame
assert all(x.startswith(b"MIEL375 ") and pair in x for x in (blocked, frame))
assert not valid(frame.replace(b"12345678", b"12345679"))
body = frame.partition(b" sha256=")[0]
for bad in (b"", pair * 2, pair[:-1], pair.replace(b"00000001", b"unknown"),
            pair.replace(b"12345678", b"ghijklmn")):
    damaged = body.replace(pair, bad)
    assert not valid(damaged + b" sha256=" + sha256(damaged).hexdigest().encode())
Path("received375.txt").write_bytes(frame + b"\n")
print("V375_PAIR_OK")
