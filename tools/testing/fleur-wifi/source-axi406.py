"""Сверка кандидатов AXI по MiCode и штатному Gen4m для fleur."""
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import sys
import tarfile

from lk355 import require

archive, module = map(Path, sys.argv[1:])
require(sha256(archive.read_bytes()).hexdigest() ==
        "772cfe5dcb5af6e9aaf56aa391784e08091de583d7bb3bd2e4bd57f8d787c248", "MiCode")
require(sha256(module.read_bytes()).hexdigest() ==
        "f93168c5de4a2037d6c2534545c793ee66086df7a67354201b3c51132e3874e3", "Gen4m")
with tarfile.open(archive) as tar:
    suffix = "/connectivity/wlan/core/gen4m/chips/soc2_1x1/soc2_1x1.c"
    names = [name for name in tar.getnames() if name.endswith(suffix)]
    require(len(names) == 1, "soc2_1x1.c")
    source = tar.extractfile(names[0]).read().decode("utf-8")

pc = source.index("void soc2_1x1ShowHifInfo(")
body = source[pc:source.index("\n}", pc)]
registers = re.findall(r"HAL_MCR_RD\(prAdapter, (0x[0-9a-fA-F]+), &u4Value\);", body)
require(list(map(lambda word: int(word, 16), registers[:5])) ==
        [0xbc010, 0xbc014, 0xbc018, 0xbc01c, 0xbc020], "offsets")
require("Conn2ap axi gals bus info" in body and "Conn_hif_off bus busy info" in body,
        "diagnostic names")
require("0x000B0000" in source, "host map")

dis = subprocess.check_output(["aarch64-linux-gnu-objdump", "-dr",
                               "--disassemble=soc2_1x1ShowHifInfo", module], text=True)
for address, insn in ((0x1722c0, "52980201"), (0x1722cc, "72a00161"),
                      (0x172338, "110012a1"), (0x172394, "110022a1"),
                      (0x1723f0, "110032a1"), (0x17244c, "110042a1")):
    require(re.search(rf"^\s*{address:x}:\s+{insn}\s", dis, re.M), hex(address))
for address in (0x1722d4, 0x172340, 0x17239c, 0x1723f8, 0x172454):
    require(re.search(rf"^\s*{address:x}:\s+R_AARCH64_CALL26\s+kalDevRegRead$", dis, re.M),
            hex(address))
print("V406_AXI_CANDIDATES_OK offsets=bc010,bc014,bc018,bc01c,bc020 semantics=diagnostic")
