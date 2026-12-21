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
version = int(sys.argv[3]) if len(sys.argv) > 3 else 377
previous = {377: 375, 378: 377}[version]
require(sha256(source).hexdigest() == PINS[previous], "base")
kernel, ram, dt = unpack(source)
module = Path(sys.argv[2]).read_bytes()
require(b"apc0=%08x apc1=%08x" in module and b"__arm_smccc_smc" in module, "native")
files, trailer = entries(gzip.decompress(ram))
fields = files["miel-observe351.ko"][0]
fields[6] = len(module)
files["miel-observe351.ko"] = fields, module
meta, report = files["report345"]
if version == 377:
    start = report.index("# Выдаём только".encode())
    end = report.index(b'body="$body $emi', start)
    report = report[:start] + Path(__file__).with_name("fields377").read_bytes() + report[end:]
else:
    require(b"control31=%s reads=%u" in module, "control")
    # Строка контроля относится к тому же сеансу, что и все три региона.
    marker = b'            if ($1 ~ /^region='
    require(report.count(marker) == 1, "parser")
    report = report.replace(marker, b"""            if ($0 ~ /^control31=(match|zero|changed|invalid|mismatch) reads=8$/) {
                if (count || done || control) bad=1
                control=substr($1,11)
            } else if ($1 ~ /^region=""")
    report = report.replace(b"reason && count==3", b"reason && count==3 && control")
    report = report.replace(b'words["region=29"]\n', b'words["region=29"], control\n')
    report = report.replace(b'apc29=$8"', b'apc29=$8 control31=$9"')
report = report.replace(f"MIEL{previous} ".encode(), f"MIEL{version} ".encode())
subprocess.run(["dash", "-n"], input=report, check=True)
meta[6] = len(report)
files["report345"] = meta, report
raw = b"".join(record(k, *v) for k, v in files.items()) + record("TRAILER!!!", trailer, b"")
ram = gzip.compress(raw.ljust(align(len(raw), 512), b"\0"), mtime=0, compresslevel=9)
blob = pack(source, kernel, ram, dt)
layout(blob)
require(unpack(blob) == [kernel, ram, dt], "components")
require(entries(gzip.decompress(ram)) == (files, trailer), "archive")
name = f"boot-b-v{version}-wifi.img"
Path(name).write_bytes(blob)
Path("SHA256SUMS").write_text(f"{sha256(blob).hexdigest()}  {name}\n", encoding="ascii")
print(f"V{version}_IMAGE_OK", len(blob), sha256(blob).hexdigest(), sha256(kernel).hexdigest())
