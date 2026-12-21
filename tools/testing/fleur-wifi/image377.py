"""Обновляем только отчёт и модуль чтения EMI поверх v375."""
import gzip
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

from boot352 import align, entries, pack, record, unpack
from lk355 import layout, require
from ready352 import PINS

source = Path(sys.argv[1]).read_bytes()
require(sha256(source).hexdigest() == PINS[375], "v375")
kernel, ram, dt = unpack(source)
module = Path(sys.argv[2]).read_bytes()
require(b"apc0=%08x apc1=%08x" in module and b"__arm_smccc_smc" in module, "native")
files, trailer = entries(gzip.decompress(ram))
fields = files["miel-observe351.ko"][0]
fields[6] = len(module)
files["miel-observe351.ko"] = fields, module
meta, report = files["report345"]
start = report.index("# Выдаём только".encode())
end = report.index(b'body="$body $emi', start)
report = report[:start].replace(b"MIEL375 ", b"MIEL377 ") + (
    Path(__file__).with_name("fields377").read_bytes() + report[end:])
subprocess.run(["dash", "-n"], input=report, check=True)
meta[6] = len(report)
files["report345"] = meta, report
raw = b"".join(record(k, *v) for k, v in files.items()) + record("TRAILER!!!", trailer, b"")
ram = gzip.compress(raw.ljust(align(len(raw), 512), b"\0"), mtime=0, compresslevel=9)
blob = pack(source, kernel, ram, dt)
layout(blob)
require(unpack(blob) == [kernel, ram, dt], "components")
require(entries(gzip.decompress(ram)) == (files, trailer), "archive")
name = "boot-b-v377-wifi.img"
Path(name).write_bytes(blob)
Path("SHA256SUMS").write_text(f"{sha256(blob).hexdigest()}  {name}\n", encoding="ascii")
print("V377_IMAGE_OK", len(blob), sha256(blob).hexdigest(), sha256(kernel).hexdigest())
