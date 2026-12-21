"""Сверяем контроль AP при неизменной картине нулей на 18, 27 и 29."""
from hashlib import sha256
from pathlib import Path

from lk355 import require
from receive345 import valid


def signed(body):
    return body + b" sha256=" + sha256(body).hexdigest().encode()


for i, status in enumerate(("match", "zero", "mismatch", "changed", "invalid")):
    lines = Path(f"model{i}/B.log").read_bytes().splitlines()
    blocked, frame = [line for line in lines if line.startswith(b"MIEL378 ")]
    require(valid(blocked) and b"control31=" not in blocked, "blocked")
    require(valid(frame) and len(frame) < 512, "frame")
    body = frame.partition(b" sha256=")[0]
    field = f" control31={status}".encode()
    require(field + b" lock=unknown " in body and b" stop=profile-mismatch " in body, status)
    for region in (18, 27, 29):
        require(f" r{region}=zero:unknown ".encode() in body, "range")
        require(f" apc{region}=00000000:00000000 ".encode() in body, "apc")
    for replacement in (b"", field * 2, b" control31=ok"):
        require(not valid(signed(body.replace(field, replacement))), "malformed")
    previous = body.replace(field, b"").replace(b"MIEL378 ", b"MIEL377 ")
    require(valid(signed(previous)), "compatibility")
    if not i:
        Path("received378.txt").write_bytes(frame + b"\n")
print("V378_CONTROL_OK models=5 control_reads=8 target_reads=24")
