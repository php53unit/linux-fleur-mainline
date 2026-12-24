"""Изолированные копии свойств v65 под /chosen без регистрации устройств."""
from hashlib import sha256
from pathlib import Path
from subprocess import check_call, check_output
import sys

src, dst = sys.argv[1:]
if sha256(Path(src).read_bytes()).hexdigest() != "5ff2d69d0cc74e385ac3cff854792ce67c1eb7b8a079787c75fa1c960d9c03d8":
    raise SystemExit("v65 DT mismatch")

nodes = {
    "/wifi@18000000": "compatible status reg interrupts memory-region",
    "/consys@18002000": "compatible status reg phandle clocks clock-names memory-region",
    "/miel-wifi-resources": "compatible status resets reset-names xiaomi,consys xiaomi,scpsys xiaomi,infracfg xiaomi,infra-owner vcn18-supply vcn28-supply vcn33-supply mboxes mbox-names",
    "/toprgu@10007000": "compatible status phandle #reset-cells xiaomi,miel-v21-conn-reset",
    "/sspm@10400000": "compatible status phandle #mbox-cells reg reg-names",
    "/pwrap@1000d000": "compatible reg",
    "/scpsys@10001000": "phandle #clock-cells",
    "/infracfg_ao@10001000": "phandle #clock-cells",
    "/soc/clock-controller@10000000": "phandle",
}
for rail in ("vcn18", "vcn28", "vcn33"):
    nodes["/miel-vcn-supplies/" + rail] = "phandle regulator-name"

for prefix, delta in (("/chosen/v65", 0x8000), ("/chosen/bad339", 0x9000)):
    for node, props in nodes.items():
        for key in props.split():
            kind = "s" if key in ("compatible", "status", "regulator-name") or key.endswith("-names") else "x"
            # Используем настоящие резервы гостя. Другие ссылки локальны для каждой копии.
            file = dst if key == "memory-region" else src
            values = check_output(["fdtget", "-t", kind, file, node, key], text=True).split()
            if key in ("phandle", "resets", "clocks", "mboxes") or key.endswith("-supply") or key.startswith("xiaomi,"):
                stride = 2 if key in ("resets", "clocks", "mboxes") else 1
                for i in range(0, len(values), stride):
                    values[i] = f"{int(values[i], 16) + delta:x}"
            if prefix == "/chosen/bad339" and key == "resets":
                values[1] = "9"
            check_call(["fdtput", "-p", "-t", kind, dst, prefix + node, key, *values])
