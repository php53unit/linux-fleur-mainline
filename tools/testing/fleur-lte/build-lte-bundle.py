#!/usr/bin/env python3
"""Собрать комплект для ручного запуска LTE после чистой загрузки."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--provider", type=Path, required=True)
parser.add_argument("--ccci", type=Path, required=True)
parser.add_argument("--output", type=Path, required=True)
args = parser.parse_args()
lab = Path(__file__).resolve().parent
out = args.output.resolve()
out.mkdir(parents=True, exist_ok=True)
if any(out.iterdir()):
    parser.error("каталог комплекта должен быть пустым")
versions = []
for module in (args.provider, args.ccci):
    versions.append(subprocess.check_output(
        ["modinfo", "-F", "vermagic", str(module)], text=True).strip())
if not versions[0] or versions[0] != versions[1]:
    parser.error("модули собраны для разных ядер")
files = {"fleur-md1-provider.ko": args.provider, "fleur-ccci.ko": args.ccci}
for name in ("fleur-md1-start.py", "fleur-lte-at.py", "run-lte-session.py"):
    files[name] = lab / name
for name, path in files.items():
    shutil.copyfile(path, out / name)
manifest = {"kernel": versions[0].split()[0], "sha256": {
    name: hashlib.sha256((out / name).read_bytes()).hexdigest() for name in files}}
(out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
print(out)
