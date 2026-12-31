# SPDX-License-Identifier: GPL-2.0-only
from hashlib import sha256
from pathlib import Path
import sys

root = Path(sys.argv[1]) / "slot-b-v53-wifi/src"
data = (root / "scpsys/clocks.h").read_bytes()
if sha256(data).hexdigest() != "62402a552f1e7bfcb44c9fbeededd7f136ea4b2b534f1cdd1c63fa5570762cde":
    raise SystemExit("clocks.h")
native = (root / "pwrap/native32.h").read_text()
if "!o->protect_off" not in native or "n->o->protect_off(n->dev, set)" not in native:
    raise SystemExit("protect_off")
s = data.decode()
# Сохраняем проверки владения и опрос, исключаем регистрацию часов.
print("/* SPDX-License-Identifier: GPL-2.0 */")
print("#include <linux/clk-provider.h>")
print(s[s.index("enum sp_bank"):s.index("static int sp_gate")].rstrip())
print(s[s.index("static int sp_protect"):s.index("/* Два запроса")].rstrip())
