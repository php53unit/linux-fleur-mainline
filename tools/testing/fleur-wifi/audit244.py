# SPDX-License-Identifier: GPL-2.0-only
from hashlib import sha256
from pathlib import Path
import sys

root = Path(sys.argv[1])
source = (root / "sspm/authority.h").read_bytes()
if sha256(source).hexdigest() != "cb71237c0a17b4ed1261fddb3edd008c73fe491ca8107f084ac3f0e7cff01b87":
    raise SystemExit("authority.h")
rows = (root / "live72.log").read_text(encoding="utf-8").splitlines()
status = "registered=1 resources=17 irq=6 irq_claimed=0 owner=internal mapped=0 rc=-61 blocked=0 sent=0 plt=unknown alive=unknown pmic=unknown service=unknown pmic_tx=0 rf_allowed=0"
idle = "channel=2 state=idle flags=0 reads=48 service=unknown tx=0 clear=0"
if [r for r in rows if r.startswith(("registered=", "channel=2 "))] != [status, idle, status]:
    raise SystemExit("live72.log")
s = source.decode("utf-8")
# Исключаем вложенную структуру ответа, которую функция не читает.
body = s[s.index("struct miel_facts {"):s.index("/* Проверка при probe")]
body += s[s.index("static int owner_check("):s.index("static int owner_take(")]
print("/* SPDX-License-Identifier: GPL-2.0-only */")
print("#include <linux/bitfield.h>")
print(body.replace("\tstruct sspm_seen pmic;\n", "").replace("owner_check", "owner_check244").rstrip())
