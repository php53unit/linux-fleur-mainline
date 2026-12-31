#!/usr/bin/python3
"""Проверки восстановления копии без доступа к модему."""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tarfile
import tempfile
from types import SimpleNamespace
import unittest

spec = importlib.util.spec_from_file_location("cache", Path(__file__).with_name("fleur-md1-cache.py"))
cache = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cache)


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.start = SimpleNamespace(BASE=self.root)
        self.entries = {f"{'ZXYV'[i % 4]}/{i}": [hashlib.sha256(b"test").hexdigest(), 0o600]
                        for i in range(463)}

    def tearDown(self):
        self.tmp.cleanup()

    def archive(self, corrupt=False, extra=False):
        data = json.dumps(self.entries).encode()
        (self.root / "ram-manifest.sha256").write_text(hashlib.sha256(data).hexdigest())
        archive = self.root / "test.tar"
        with tarfile.open(archive, "w") as tar:
            def add(name, content):
                item = tarfile.TarInfo(name)
                item.size = len(content)
                tar.addfile(item, io.BytesIO(content))
            add("files.json", data)
            for i, name in enumerate(self.entries):
                add("fs/" + name, b"bad" if corrupt and i == 0 else b"test")
            if extra:
                add("../escape", b"bad")
        return archive

    def test_restore_files(self):
        dest = self.root / "out"
        dest.mkdir()
        cache.unpack(self.archive(), dest, self.start)
        for name in self.entries:
            path = dest / "fs" / name
            self.assertEqual(path.read_bytes(), b"test")
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_reject_tampered_and_extra(self):
        for corrupt, extra in ((True, False), (False, True)):
            with tempfile.TemporaryDirectory(dir=self.root) as tmp:
                with self.assertRaises(RuntimeError):
                    cache.unpack(self.archive(corrupt, extra), Path(tmp), self.start)

    def test_reject_path(self):
        name = next(iter(self.entries))
        self.entries["Z/../../escape"] = self.entries.pop(name)
        archive = self.archive()
        with self.assertRaises(RuntimeError):
            cache.unpack(archive, self.root, self.start)


if __name__ == "__main__":
    unittest.main()
