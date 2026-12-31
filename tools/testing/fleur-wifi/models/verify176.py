from pathlib import Path
import sys

want = []
for i in range(256):
    eligible = i % 8 == 1
    checked = eligible and not i & 8
    allowed = eligible and i & 24 != 16
    deferred = allowed and bool(i & 32)
    sent = allowed and not deferred
    result = (0, 1, 0, 1)[i // 64] if sent else -1
    want.append(f"V176_FW {i} {int(checked)} {int(deferred)} {result} "
                f"{int(sent or bool(i & 4))} {int(not sent)}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V176_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V176_MISMATCH "+mode+" "+str(got[:4]))
print("V176_OK passes=2 rows=256 hardware=0")
