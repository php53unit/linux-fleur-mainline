from pathlib import Path
import sys

want = []
for i in range(128):
    failed = i & 5 == 1
    entered = not i & 16
    refs = i // 64
    polls = (i % 2) + int(failed and entered)
    process = entered and (not failed or bool(i & 8))
    want.append(f"V175_PM {i} {'c0000001' if failed else '0'} {int(failed and i & 2 != 0)} "
                f"{polls} {int(process)} {int(entered and i & 32 != 0)} "
                f"{refs + 1 if entered else -1} {refs}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V175_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V175_MISMATCH "+mode+" "+str(got[:4]))
print("V175_OK passes=2 rows=128 hardware=0")
