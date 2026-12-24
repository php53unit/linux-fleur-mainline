# SPDX-License-Identifier: GPL-2.0-only
from hashlib import sha256
from pathlib import Path
import sys

root = Path(sys.argv[1])
for n, row in (
    (70, "platform_ack=1 word=0x00000001 fresh=unknown ack_clear=0 tx=0"),
    (71, "sent=1 rc=0 reply=nonzero pmic=disabled free=1 ask=1 edge=1 idle=1"),
    (72, "channel=2 state=idle flags=0 reads=48 service=unknown tx=0 clear=0"),
):
    log = root / f"slot-b-v{n}-wifi/live{n}.log"
    if log.read_text(encoding="utf-8").splitlines().count(row) != 1:
        raise SystemExit(log.name)
src = (root / "slot-b-v71-wifi/sspm/alive71.h").read_bytes()
if sha256(src).hexdigest() != "749164cd9409903631cf6a67011f6f0a831fa4ebccb823c2e79f2fc1934db66b":
    raise SystemExit("alive71.h")
s = src.decode("utf-8")
# Граница теста строго перед первой записью W1C.
body = s[s.index("if (c->sent71)"):s.index("#ifdef MIEL_VIRTUAL", s.index("if (c->sent71)"))]
body = body.replace("state71(l, g, r, &state)", "sample246(c, &state)")
body = body.replace("readl(io->rx)", "c->reply[c->reads++]").replace("\t\tusleep_range(20, 50);\n", "")
print("/* SPDX-License-Identifier: GPL-2.0-only */")
print("static int entry246(struct replay246 *c)\n{\n\tu32 state;\n\tint rc, i;\n")
print("\t" + body + "\treturn 0;\n}")
