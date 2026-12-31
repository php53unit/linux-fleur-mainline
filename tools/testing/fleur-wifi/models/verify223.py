from pathlib import Path
import sys

rows = ("MSC 1 0", "MCS 1 0", "SMC 0 1", "SCM 0 1", "CMS 0 0", "CSM 0 0",
        "MS 1 0", "SM 0 1", "MPS 1 1", "SPM 1 1", "PMS 1 0", "PSM 0 1")
want = ["V223_BIT " + row for row in rows]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V223_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V223_MISMATCH "+mode+" "+str(got[:4]))
print("V223_OK passes=2 rows=12 hardware=0")
