#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Проверить ожидание поставщиков без доступа к устройству."""
from pathlib import Path
import os
import subprocess
import tempfile

lab = Path(__file__).resolve().parent
script = (lab / "wait-wifi-resources.sh").read_text()
subprocess.run(["sh", "-n", str(lab / "wait-wifi-resources.sh")], check=True)
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    for name in ("miel-vcn-supplies", "miel-wifi-resources"):
        (root / "sys/bus/platform/devices" / name).mkdir(parents=True)
    (root / "sys/module").mkdir()
    (root / "bin").mkdir()
    insmod = root / "bin/insmod"
    insmod.write_text("""#!/bin/sh
n=0
test ! -f "$ROOT/count" || n=$(cat "$ROOT/count")
n=$((n+1))
echo "$n" > "$ROOT/count"
test "$n" -ge "${READY_AT:-99}" || exit 1
for d in miel-vcn-supplies miel-wifi-resources; do
    ln -s /driver "$ROOT/sys/bus/platform/devices/$d/driver"
done
""")
    insmod.chmod(0o755)
    sleep = root / "bin/sleep"
    sleep.write_text("#!/bin/sh\nexit 0\n")
    sleep.chmod(0o755)
    test = root / "wait"
    test.write_text(script.replace("/sys/", str(root / "sys") + "/"))
    env = dict(os.environ, ROOT=str(root), PATH=str(root / "bin") + ":" + os.environ["PATH"])
    assert subprocess.run(["sh", test], env=env).returncode != 0
    assert (root / "count").read_text().strip() == "12"
    (root / "count").unlink()
    assert subprocess.run(["sh", test], env=dict(env, READY_AT="3")).returncode == 0
    assert (root / "count").read_text().strip() == "3"
    assert subprocess.run(["sh", test], env=env).returncode == 0
    assert (root / "count").read_text().strip() == "3"
print("MIEL_WIFI_WAIT_OK")
