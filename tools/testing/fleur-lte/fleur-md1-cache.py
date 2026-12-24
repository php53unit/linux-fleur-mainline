#!/usr/bin/python3
"""Закрытая копия проверенного набора MD1 для восстановления в tmpfs."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import stat
import tarfile
import tempfile

BASE = Path("/usr/local/lib/fleur-lte")
CACHE = Path("/var/lib/fleur-md1-cache")
RAM = Path("/run/fleur-md1")
ARCHIVE = CACHE / "working.tar"


def startup():
    spec = importlib.util.spec_from_file_location("start", BASE / "fleur-cellular-start.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def private(path, directory=False):
    info = path.lstat()
    require((stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode))
            and info.st_uid == 0 and not info.st_mode & 0o077, "небезопасное хранилище")


def manifest(data, start):
    require(hashlib.sha256(data).hexdigest() ==
            (start.BASE / "ram-manifest.sha256").read_text().strip(), "манифест не совпал")
    entries = json.loads(data)
    require(type(entries) is dict and len(entries) == 463, "неверный манифест")
    for name, (digest, mode) in entries.items():
        parts = PurePosixPath(name).parts
        require(len(parts) >= 2 and parts[0] in ("Z", "X", "Y", "V")
                and all(p not in (".", "..") for p in parts)
                and str(PurePosixPath(name)) == name and not name.startswith("/")
                and isinstance(digest, str) and len(digest) == 64
                and type(mode) is int and 0 <= mode <= 0o777, "неверная запись")
    return entries


def seal(start):
    start.verify_boot()
    start.verify_tree()
    CACHE.mkdir(mode=0o700, exist_ok=True)
    private(CACHE, True)
    require(not ARCHIVE.exists() and not ARCHIVE.is_symlink(), "копия уже существует")
    fd, tmp = tempfile.mkstemp(dir=CACHE)
    try:
        with os.fdopen(fd, "wb") as stream, tarfile.open(fileobj=stream, mode="w") as tar:
            data = (RAM / "files.json").read_bytes()
            entries = manifest(data, start)
            for name in ["files.json"] + ["fs/" + n for n in sorted(entries)]:
                path = RAM / name
                info = tarfile.TarInfo(name)
                info.size = path.stat().st_size
                info.mode = 0o600
                with path.open("rb") as source:
                    tar.addfile(info, source)
        os.replace(tmp, ARCHIVE)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def unpack(archive, dest, start):
    # Извлекаем только перечисленные обычные файлы, без ссылок и путей из заголовков.
    with tarfile.open(archive, "r:") as tar:
        members = tar.getmembers()
        require(len(members) == 464 and all(m.isfile() for m in members), "неверный архив")
        by_name = {m.name: m for m in members}
        require(len(by_name) == len(members) and "files.json" in by_name, "повтор записи")
        item = by_name["files.json"]
        require(item.size <= 1000000, "слишком большой манифест")
        data = tar.extractfile(item).read()
        entries = manifest(data, start)
        require(set(by_name) == {"files.json"} | {"fs/" + n for n in entries}, "лишние файлы")
        (dest / "files.json").write_bytes(data)
        (dest / "files.json").chmod(0o600)
        for n in "ZXYV":
            (dest / "fs" / n).mkdir(mode=0o700, parents=True)
        for name, (digest, mode) in entries.items():
            item = by_name["fs/" + name]
            require(0 <= item.size <= 128 * 1024 * 1024, "неверный размер файла")
            path = dest / "fs" / name
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            content = tar.extractfile(item).read()
            require(hashlib.sha256(content).hexdigest() == digest, "файл не совпал")
            path.write_bytes(content)
            path.chmod(mode)


def restore(start):
    start.verify_boot()
    require(start.tmpfs(Path("/run")), "/run не в tmpfs")
    private(CACHE, True)
    private(ARCHIVE)
    if RAM.exists() or RAM.is_symlink():
        start.verify_tree()
        require((RAM / "verified").read_text() == "fleur-md1-ram-v1\n", "нет маркера")
        return
    with tempfile.TemporaryDirectory(prefix="fleur-restore-", dir="/run") as tmp:
        dest = Path(tmp) / "tree"
        dest.mkdir(mode=0o700)
        unpack(ARCHIVE, dest, start)
        original = start.RAM
        try:
            start.RAM = dest
            start.verify_tree()
        finally:
            start.RAM = original
        marker = dest / "verified"
        marker.write_text("fleur-md1-ram-v1\n")
        marker.chmod(0o600)
        dest.rename(RAM)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seal", action="store_true")
    args = parser.parse_args()
    require(os.geteuid() == 0, "нужен root")
    start = startup()
    if args.seal:
        seal(start)
    else:
        restore(start)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, tarfile.TarError):
        raise SystemExit("Проверка копии MD1 не пройдена")
