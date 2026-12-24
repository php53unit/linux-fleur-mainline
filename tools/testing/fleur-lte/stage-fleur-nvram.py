#!/usr/bin/python3
"""Подготовка проверенной рабочей копии MD1 в tmpfs на ПК."""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile

IMAGES = ("nvdata.bin", "protect1.bin", "protect2.bin")
LAYOUT = (("nvdata.bin", "/md", "Z"), ("protect1.bin", "/md", "X"),
          ("protect2.bin", "/md", "Y"), ("nvdata.bin", "/md_cmn", "V"))


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def ram(path):
    p = subprocess.run(["findmnt", "-n", "-o", "FSTYPE", "-T", str(path)],
                       capture_output=True, text=True, check=True)
    return p.stdout.strip() == "tmpfs"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backup", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    if not out.is_dir() or not ram(out) or any(out.iterdir()) or out.stat().st_mode & 0o077:
        parser.error("нужен пустой закрытый каталог tmpfs")
    hashes = {Path(line.split(maxsplit=1)[1].strip().lstrip("*")).name: line.split()[0]
              for line in (args.backup / "manifest.sha256").read_text().splitlines()
              if len(line.split()) == 2}
    if not all(digest(args.backup / name) == hashes.get(name) for name in IMAGES):
        parser.error("контрольные суммы исходных образов не совпали")
    fs = out / "fs"
    fs.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        work = Path(tmp)
        for name in IMAGES:
            image = work / name
            shutil.copyfile(args.backup / name, image)
            check = subprocess.run(["e2fsck", "-p", str(image)], stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL)
            if check.returncode not in (0, 1):
                raise RuntimeError("проверка временной копии ext4 не пройдена")
        for name, source, dest in LAYOUT:
            target = work / ("extract-" + dest)
            target.mkdir()
            subprocess.run(["debugfs", "-R", f"rdump {source} {target}", str(work / name)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
            extracted = target / source.lstrip("/")
            if not extracted.is_dir():
                raise RuntimeError("каталог отсутствует в образе")
            shutil.move(str(extracted), fs / dest)
            (fs / dest).chmod(0o700)
            # debugfs может применить umask при извлечении. Восстанавливаем
            # режимы файлов из inode и сверяем содержимое с рабочим образом.
            for path in (fs / dest).rglob("*"):
                if path.is_symlink():
                    raise RuntimeError("неожиданная ссылка в образе")
                if not path.is_file():
                    continue
                relative = path.relative_to(fs / dest).as_posix()
                if any(c in relative for c in ('"', chr(92), chr(10))):
                    raise RuntimeError("неподдерживаемое имя файла")
                location = source + "/" + relative
                def inspect(command):
                    return subprocess.run(["debugfs", "-R", command, str(work / name)],
                                          capture_output=True, check=True).stdout
                metadata = inspect(f'stat "{location}"')
                mode = re.search(rb"Mode:\s*([0-7]{4})", metadata)
                if not mode or hashlib.sha256(inspect(f'cat "{location}"')).hexdigest() != digest(path):
                    raise RuntimeError("проверка файла рабочей копии не пройдена")
                path.chmod(int(mode.group(1), 8))
    files = {}
    for path in fs.rglob("*"):
        info = path.lstat()
        if stat.S_ISREG(info.st_mode):
            files[str(path.relative_to(fs))] = [digest(path), stat.S_IMODE(info.st_mode)]
        elif not stat.S_ISDIR(info.st_mode):
            raise RuntimeError("неподдерживаемый тип файла")
    if len(files) != 463:
        raise RuntimeError("неожиданное число файлов")
    manifest = out / "files.json"
    manifest.write_text(json.dumps(files, ensure_ascii=True, sort_keys=True), encoding="utf-8")
    manifest.chmod(0o600)
    print("Подготовлено файлов", len(files))


if __name__ == "__main__":
    main()
