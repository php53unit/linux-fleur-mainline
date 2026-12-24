#!/usr/bin/env python3
"""Упаковать ядро с отключённой привязкой домена MD1."""
import argparse
from pathlib import Path
import struct
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
for name in ("base", "image", "dtc_dir", "output"):
    p.add_argument(name, type=Path)
p.add_argument("--pwrap", type=Path, help="Модуль общего владельца PWRAP")
a = p.parse_args()
base = a.base.read_bytes()
if base[:8] != b"ANDROID!":
    raise ValueError("Нет заголовка Android boot")
ks, _, rs, _, ss, _, _, page, version, _ = struct.unpack_from("<10I", base, 8)
if version != 2 or ss or not page or page & (page - 1):
    raise ValueError("Ожидался boot v2")
align = lambda n: (n + page - 1) // page * page
offset = page + align(ks) + align(rs)
length = struct.unpack_from("<I", base, 1648)[0]
table = base[offset:offset + length]
magic, total, _, entry, count, entry_size, _, _ = struct.unpack_from(">8I", table)
if magic != 0xd7b7ab1e or count != 1 or entry_size != 32 or total > len(table):
    raise ValueError("Неизвестная таблица DTB")
size, pos = struct.unpack_from(">II", table, entry)
if pos + size > total:
    raise ValueError("DTB выходит за границы таблицы")
lab = Path(__file__).resolve().parent
dtc = (a.dtc_dir / "dtc").resolve()
fdtoverlay = (a.dtc_dir / "fdtoverlay").resolve()
with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    (d / "base.dtb").write_bytes(table[pos:pos + size])
    subprocess.run(["python3", str(lab / "prepare-md1-dt.py"), str(d / "base.dtb"),
                    str(d / "patched.dtb"), "--dtc", str(dtc), "--fdtoverlay",
                    str(fdtoverlay), "--overlay-out", str(d / "md1.dtbo")], check=True)
    extra = []
    if a.pwrap:
        import gzip
        import sys
        sys.path.insert(0, str(lab.parent / "fleur-wifi"))
        from boot352 import align as pad, entries, record, unpack
        _, ram, _ = unpack(base)
        files, trailer = entries(gzip.decompress(ram))
        old_meta, old_module = files["miel-pwrap.ko"]
        new_module = a.pwrap.read_bytes()
        if not new_module.startswith(b"\x7fELF"):
            raise ValueError("Ожидался модуль ELF")
        (d / "old.ko").write_bytes(old_module)
        (d / "new.ko").write_bytes(new_module)
        def magic(path):
            return subprocess.check_output(["modinfo", "-F", "vermagic", str(path)]).strip()
        def exports(path):
            lines = subprocess.check_output(["nm", str(path)], text=True).splitlines()
            return {line.split()[-1][len("__ksymtab_"):] for line in lines
                    if " __ksymtab_" in line}
        if magic(d / "old.ko") != magic(d / "new.ko"):
            raise ValueError("Версии модулей PWRAP различаются")
        required = {"miel_pwrap_md1_rail411_" + x for x in ("snapshot", "prepare", "restore")}
        if not (exports(d / "old.ko") | required) <= exports(d / "new.ko"):
            raise ValueError("Новый PWRAP теряет необходимые экспорты")
        meta = old_meta.copy()
        meta[6] = len(new_module)
        files["miel-pwrap.ko"] = meta, new_module
        raw = b"".join(record(k, *v) for k, v in files.items()) + record("TRAILER!!!", trailer, b"")
        new_ram = gzip.compress(raw.ljust(pad(len(raw), 512), b"\0"), mtime=0, compresslevel=9)
        if entries(gzip.decompress(new_ram)) != (files, trailer):
            raise ValueError("Проверка ramdisk не пройдена")
        (d / "ram.gz").write_bytes(new_ram)
        extra = ["--ramdisk", str(d / "ram.gz")]
    subprocess.run(["python3", str(lab.parent / "fleur-display/pack.py"), str(a.base.resolve()),
                    str(a.image.resolve()), str(d / "md1.dtbo"), str(fdtoverlay),
                    str(a.output.resolve()), *extra], check=True)
