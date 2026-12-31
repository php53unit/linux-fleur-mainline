"""Пассивная сверка DTB и клиента PMIC из initramfs v65."""
import hashlib
from pathlib import Path
import re
import struct
import subprocess
import sys

tree, module = map(Path, sys.argv[1:])
blob = tree.read_bytes()
if hashlib.sha256(blob).hexdigest() != "5ff2d69d0cc74e385ac3cff854792ce67c1eb7b8a079787c75fa1c960d9c03d8":
    raise SystemExit("V241_DTB")
if hashlib.sha256(module.read_bytes()).hexdigest() != "a4360a86eb34c67746061cd1d994bda4b9a50cd463d05ced6e57cb6b2708f406":
    raise SystemExit("V241_MODULE")

def get(node, key, fmt="s"):
    return subprocess.check_output(["fdtget", "-t", fmt, tree, node, key], text=True).split()

ctrl, client = "/sspm@10400000", "/miel-wifi-resources"
if (get(client, "mbox-names") != ["pmic"] or
        get(client, "mboxes", "x") != get(ctrl, "phandle", "x") + ["2"] or
        get(ctrl, "#mbox-cells", "x") != ["1"] or
        "xiaomi,miel-v23-sspm" not in get(ctrl, "compatible") or
        any(get(node, "status") != ["okay"] for node in (ctrl, client))):
    raise SystemExit("V241_ROUTE")
# FDT_BEGIN_NODE непосредственно перед именем, без начального слеша.
start = struct.unpack_from(">I", blob, 8)[0]
length = struct.unpack_from(">I", blob, 36)[0]
if blob[start:start+length].count(struct.pack(">I", 1) + b"sspm@10400000\0") != 1:
    raise SystemExit("V241_NAME")
strings = subprocess.check_output(["aarch64-linux-gnu-readelf", "-p", ".rodata.str1.8", module], text=True)
dis = subprocess.check_output(["aarch64-linux-gnu-objdump", "-dr", module], text=True)
body = dis.split("<miel_vcn18_pulse47>:", 1)[1].split("\n\n", 1)[0]
if not re.search(r"\[\s*60\]\s+/sspm@10400000$", strings, re.M):
    raise SystemExit("V241_STRING")
for addr, marker in (("674", "12800256"), ("6d0", "f9400b60"),
                     ("6d8", r"R_AARCH64_ADD_ABS_LO12_NC\s+\.rodata.str1.8\+0x60"),
                     ("6dc", r"R_AARCH64_CALL26\s+strcmp"), ("6e0", "2a0003f6"),
                     ("6ec", "35fffc56"), ("6f8", r"R_AARCH64_CALL26\s+mbox_request_channel_byname")):
    if not re.search(rf"^\s*{addr}:\s+{marker}\b", body, re.M):
        raise SystemExit("V241_CODE " + addr)
print("V241_ROUTE pmic=2 node=sspm@10400000 expected=/sspm@10400000 mismatch=-19")
