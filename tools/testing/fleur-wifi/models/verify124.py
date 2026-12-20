from pathlib import Path
import sys, hashlib

locks = [
    "20101 0 20101 81 12345678", "60501 1 60501 cd 60501", "60501 0 20101 81 12345678",
    "20101 1 20101 cf 20101", "20101 0 20101 10081 12345678", "20101 0 80701 81 12345678"
]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V124_")]
        if mode!="live" or i==2:
            if got:
                raise SystemExit("V124_MISMATCH "+mode)
            continue
        data = bytearray()
        for n,line in enumerate(got[:193]):
            fields = line.split()
            if len(fields)!=6 or fields[:2]!=["V124_WORD",str(n)]:
                raise SystemExit("V124_MISMATCH word")
            data.extend(reversed(bytes(map(int,fields[2:]))))
        if hashlib.sha256(data).hexdigest()!="6cb6decd4215b64fd0425c886c552cde55617a391d590fc26f0e4dce1c1ae696":
            raise SystemExit("V124_MISMATCH digest")
        if got[193:]!=[f"V124_LOCK {n} 1 {s}" for n,s in enumerate(locks)]:
            raise SystemExit("V124_MISMATCH lock")
print("V124_OK passes=2 words=193 locks=6 hardware=0")
