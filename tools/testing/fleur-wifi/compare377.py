"""Проверяем все шесть слов, в том числе при несовпадающих границах."""
from hashlib import sha256
from pathlib import Path

from lk355 import require
from receive345 import valid

zero = b"zero:unknown"
exact = b"exact:matches"
other = b"exact:unexpected"
empty = b"00000000:00000000"
normal = b"00b6da28:00b6db6d"
cases = [
    (zero, zero, zero, empty, empty, empty),
    (zero, zero, exact, normal, normal, normal),
    (zero, zero, exact, b"80b6da28:00b6db6d", normal, normal),
    (b"reversed:unknown", b"mismatch:unknown", other,
     b"00b6da28:00123456", normal, b"00b6da28:00654321"),
    (exact, exact, other, normal, normal, b"00b6da29:00b6db6d"),
]
for i, expected in enumerate(cases):
    lines = Path(f"model{i}/B.log").read_bytes().splitlines()
    blocked, frame = [line for line in lines if line.startswith(b"MIEL377 ")]
    require(valid(blocked) and b"emi=unread " in blocked and b" apc" not in blocked, "blocked")
    require(valid(frame) and len(frame) < 512, f"frame {i}")
    body = frame.partition(b" sha256=")[0]
    fields = dict(item.split(b"=", 1) for item in body.split()[1:])
    keys = (b"r18", b"r27", b"r29", b"apc18", b"apc27", b"apc29")
    require(tuple(fields[k] for k in keys) == expected, f"fields {i}")
    require(fields[b"stop"] == (b"profile-mismatch" if i < 3 else b"gps-conflict"), "stop")
    require(not valid(frame.replace(b"apc18=", b"apc18=f")), "checksum")
    for change in (b"apc27=", b"apc18=f", b"apc18=xx", b""):
        bad = body.replace(b"apc18=", change)
        require(not valid(bad + b" sha256=" + sha256(bad).hexdigest().encode()), "malformed")
    if i == 2:
        Path("received377.txt").write_bytes(frame + b"\n")
print("V377_FIELDS_OK cases=5")
