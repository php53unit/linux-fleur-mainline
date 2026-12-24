#!/usr/bin/env python3
"""Проверить FS на искусственных файлах во временном каталоге."""
import os
import struct
from unittest.mock import patch
from pathlib import Path
import tempfile
import unittest

import ccci_fs_backend as fs
import ccci_fs_packet as packet


class SearchTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for d in "ZXYV":
            (root / d).mkdir()
        self.root = root / "X"
        (self.root / "file1").write_bytes(b"abc")
        (self.root / "file2").write_bytes(b"defg")
        (self.root / "file2").chmod(0o400)
        (self.root / "folder").mkdir()
        (self.root / "link").symlink_to(root / "Z")
        (root / "Z" / "private").touch()
        self.backend = fs.Backend(root, None)
        self.addCleanup(self.backend.close)

    def call(self, op, *args):
        response, values = packet.decode(self.backend.dispatch(packet.encode(op, args)))
        self.assertEqual(response, 0xffff0000 | op)
        return values

    def first(self, pattern, required=0, excluded=0, limit=256):
        name = ("X:\\\\" + pattern + "\0").encode("utf-16-le")
        return self.call(0x1012, name, bytes([required]), bytes([excluded]), fs.result(limit))

    def test_search_and_handles(self):
        before = len(os.listdir("/proc/self/fd"))
        a, entry, name = self.first("file?")
        b, other, second = self.first("file?")
        self.assertNotEqual(a, b)
        self.assertEqual((entry, name), (other, second))
        file_handle, = self.call(0x1001, "X:\\file1\0".encode("utf-16-le"), fs.result(256))
        self.assertEqual(len({a, b, file_handle}), 3)
        self.assertEqual(self.call(0x1005, a), (fs.result(-10),))
        self.assertEqual(self.call(0x1014, file_handle), (fs.result(-10),))
        self.assertEqual(self.call(0x1003, a, fs.result(8))[0], fs.result(-10))
        for handle in (a, b):
            status, record, next_name = self.call(0x1013, handle, fs.result(16))
            self.assertEqual((status, len(record)), (fs.result(0), 52))
            self.assertEqual({name.decode("utf-16-le"), next_name.decode("utf-16-le")},
                             {"file1\0", "file2\0"})
            self.assertEqual(self.call(0x1013, handle, fs.result(16)),
                             (fs.result(-6), bytes(52), b""))
            self.assertEqual(self.call(0x1014, handle), (fs.result(0),))
            self.assertEqual(self.call(0x1013, handle, fs.result(16)),
                             (fs.result(-10), bytes(52), b""))
        self.first("*")
        self.assertEqual(self.call(0x1006), (fs.result(0),))
        self.assertFalse(self.backend.searches)
        self.assertEqual(len(os.listdir("/proc/self/fd")), before)

    def test_find_attributes_size_and_truncation(self):
        handle, record, name = self.first("*", required=16)
        self.assertGreater(fs.integer(handle), 0)
        self.assertEqual(name.decode("utf-16-le"), "folder\0")
        self.assertEqual(record[11:13], bytes([16, 1]))
        _, record, name = self.first("*", required=1, excluded=16)
        self.assertEqual(record[11:13], bytes([1, 1]))
        self.assertEqual(name.decode("utf-16-le"), "file2\0")
        self.assertEqual(struct.unpack_from("<I", record, 28), (4,))
        _, record, name = self.first("*", excluded=17, limit=4)
        self.assertEqual(record[11:13], bytes([0, 0]))
        self.assertEqual(name.decode("utf-16-le"), "fil\0")
        self.assertEqual(struct.unpack_from("<I", record, 28), (3,))
        self.assertEqual(self.first("FILE?"), (fs.result(-6), bytes(52), b""))
        (self.root / "[ab]").touch()
        self.assertEqual(self.first("[ab]")[2].decode("utf-16-le"), "[ab]\0")

    def test_find_reject(self):
        for pattern in ("../*", "link/*", "link", "folder/../*", "folder/", "file\0*"):
            value, record, name = self.first(pattern)
            self.assertLess(fs.integer(value), 0)
            self.assertEqual((record, name), (bytes(52), b""))
        for limit in (0, -1, 4097):
            self.assertLess(fs.integer(self.first("*", limit=limit)[0]), 0)
        for args in ([], [b"x"], [b"x", bytes(2), b"\0", fs.result(32)]):
            self.assertEqual(self.call(0x1012, *args), (fs.result(-18), bytes(52), b""))
        self.assertFalse(self.backend.searches)


class BackendTest(unittest.TestCase):
    def test_cmpt_read(self):
        with tempfile.TemporaryDirectory() as root:
            Path(root, "test").write_bytes(b"abcdef")
            backend = fs.Backend(root, "Z")
            self.addCleanup(backend.close)
            path = "Z:\\test\0".encode("utf-16-le")

            def call(mask, offset=0, whence=0, count=3, name=path, flags=0x100):
                # Независимая раскладка 40 байт. Поля MD и указатель не используются.
                args = struct.pack("<5Ii4I", mask, 9, 9, flags, 51, offset, whence,
                                   0xffffffff, count, 0xffff)
                op, fields = packet.decode(backend.dispatch(packet.encode(0x1022, (name, args))))
                self.assertEqual(op, 0xffff1022)
                status, size, read, data = fields
                self.assertEqual(read, struct.pack("<I", len(data)))
                self.assertFalse(backend.handles)
                return (*struct.unpack("<Ii", status), fs.integer(size), data)

            self.assertEqual(call(31, 2), (31, 0, 6, b"cde"))
            self.assertEqual(call(31, -2, 2, 9), (31, 0, 6, b"ef"))
            self.assertEqual(call(31, 6), (31, 0, 6, b""))
            self.assertEqual(call(27, count=0), (27, 0, 6, b""))
            self.assertEqual(call(25), (25, 0, 51, b"abc"))
            self.assertEqual(call(19), (19, 0, 6, b""))
            self.assertEqual(call(31, -1), (3, -18, 6, b""))
            missing = "Z:\\missing\0".encode("utf-16-le")
            self.assertEqual(call(31, name=missing), (0, -9, 51, b""))
            with patch("os.read", side_effect=OSError):
                self.assertEqual(call(31), (7, -18, 6, b""))
            with patch("os.lseek", side_effect=OSError):
                self.assertEqual(call(31), (3, -18, 6, b""))
            for bad in ("Z:\\..\\test", "Q:\\test", "Z:\\link"):
                if bad.endswith("link"):
                    os.symlink("test", Path(root, "link"))
                self.assertLess(call(31, name=bad.encode("utf-16-le"))[1], 0)
            self.assertLess(call(31, flags=0x20000)[1], 0)
            self.assertEqual(Path(root, "test").read_bytes(), b"abcdef")

    def test_cmpt_invalid(self):
        with tempfile.TemporaryDirectory() as root:
            backend = fs.Backend(root, "Z", writable=True)
            self.addCleanup(backend.close)
            path = "Z:\\sample\0".encode("utf-16-le")
            expected = (struct.pack("<Ii", 0, -18), bytes(4), bytes(4), b"")
            for args in ([], [path], [path, bytes(39)], [path, bytes(41)], [path, bytes(40), b""]):
                self.assertEqual(packet.decode(backend.dispatch(packet.encode(0x1022, args)))[1],
                                 expected)
            for mask, whence, count in ((0, 0, 1), (15, 0, 1), (30, 0, 1), (31, 3, 1),
                                        (63, 0, 1), (31, 0, 16385), (31, 0, 0xffffffff)):
                control = struct.pack("<10I", mask, 0, 0, 0x20000, 0, 0, whence, 0, count, 0)
                response = backend.dispatch(packet.encode(0x1022, (path, control)))
                self.assertEqual(packet.decode(response), (0xffff1022, expected))
            self.assertFalse(backend.handles)
            self.assertFalse(Path(root, "sample").exists())

    def test_read_and_reject_escape(self):
        with tempfile.TemporaryDirectory() as root:
            Path(root, "sample").write_bytes(b"abcdef")
            backend = fs.Backend(root, "X")
            try:
                def call(op, *args):
                    response, values = packet.decode(backend.dispatch(packet.encode(op, args)))
                    self.assertEqual(response, op | packet.RESPONSE_MASK)
                    return values

                path = "X:\\sample\0".encode("utf-16-le")
                handle = call(0x1001, path, fs.result(0x100))[0]
                status, size = call(0x1009, handle)
                self.assertEqual((fs.integer(status), fs.integer(size)), (0, 6))
                self.assertEqual(call(0x1009, path), (fs.result(-1), fs.result(0)))
                status, size, data = call(0x1003, handle, fs.result(3))
                self.assertEqual((fs.integer(status), fs.integer(size), data), (0, 3, b"abc"))
                self.assertEqual(fs.integer(call(0x1003, handle, fs.result(fs.MAX_READ + 1))[0]), -1)
                self.assertEqual(fs.integer(call(0x1002, handle, fs.result(1), fs.result(0))[0]), 1)
                self.assertEqual(fs.integer(call(0x1005, handle)[0]), 0)
                escape = "X:\\..\\sample\0".encode("utf-16-le")
                self.assertEqual(fs.integer(call(0x1001, escape, fs.result(0x100))[0]), -1)
                self.assertEqual(fs.integer(call(0x1001, path, fs.result(0))[0]), -1)
                os.symlink("/etc", Path(root, "link"))
                link = "X:\\link\\passwd\0".encode("utf-16-le")
                self.assertLess(fs.integer(call(0x1001, link, fs.result(0x100))[0]), 0)
            finally:
                backend.close()

    def test_fleur(self):
        with tempfile.TemporaryDirectory() as root:
            for drive in "ZXYV":
                Path(root, drive).mkdir()
                Path(root, drive, "test").write_bytes(drive.encode())
            backend = fs.Backend(root, None, writable=True)
            try:
                def path(drive, name="test"):
                    return (drive + ":\\" + name + "\0").encode("utf-16-le")

                def call(op, *args):
                    return packet.decode(backend.dispatch(packet.encode(op, args)))[1]

                ro = fs.result(0x100)
                handles = [call(0x1001, path(d), ro)[0] for d in "ZXYV"]
                self.assertEqual(len(set(handles)), 4)
                for handle, drive in zip(handles, "ZXYV"):
                    self.assertEqual(call(0x1003, handle, fs.result(1))[2], drive.encode())
                self.assertEqual(call(0x100b, path("Z"), path("X")), (fs.result(-1),))
                self.assertEqual(call(0x1001, path("W"), ro), (fs.result(-1),))
                self.assertEqual(call(0x1001, path("Z", "missing"), ro), (fs.result(-9),))
                self.assertGreater(fs.integer(call(0x1001, path("Z", ""), ro)[0]), 0)
                self.assertEqual(call(0x1008, path("Z", "")), (fs.result(-1),))
                self.assertEqual(call(0x1011, path("V"), ro, bytes(8))[1], bytes(8))
                self.assertEqual(call(0x1006), (fs.result(0),))
                self.assertEqual(call(0x1009, handles[0]), (fs.result(-10), fs.result(0)))
                self.assertEqual(call(0x1003, handles[0], fs.result(1)),
                                 (fs.result(-10), fs.result(0), b""))
                self.assertEqual(call(0x1004, handles[0], b"a", fs.result(1)),
                                 (fs.result(-10), fs.result(0)))
            finally:
                backend.close()

    def test_attributes(self):
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root, "dir")
            directory.mkdir(mode=0o700)
            item = directory / "test"
            item.write_bytes(b"sample")
            backend = fs.Backend(root, "Z")
            try:
                def attr(name):
                    path = ("Z:\\" + name + "\0").encode("utf-16-le")
                    op, values = packet.decode(backend.dispatch(packet.encode(0x1010, [path])))
                    self.assertEqual((op, len(values)), (0xffff1010, 1))
                    return fs.integer(values[0])

                self.assertEqual(attr(""), 0x10)
                self.assertEqual(attr("dir"), 0x10)
                self.assertEqual(attr("dir\\"), 0x10)
                item.chmod(0o600)
                self.assertEqual(attr("dir/test"), 0)
                item.chmod(0o400)
                self.assertEqual(attr("dir/test"), 1)
                item.chmod(0o500)
                self.assertEqual(attr("dir/test"), 0)
                self.assertEqual(attr("missing"), -9)
                self.assertLess(attr("dir/test/"), 0)
            finally:
                backend.close()

    def test_directory_isolation(self):
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root, "dir")
            directory.mkdir()
            item = directory / "file"
            item.write_bytes(b"unchanged")
            Path(root, "link").symlink_to(directory)
            os.mkfifo(Path(root, "pipe"))
            backend = fs.Backend(root, "Z", writable=True)
            try:
                def call(op, *args):
                    return packet.decode(backend.dispatch(packet.encode(op, args)))[1]

                def name(value):
                    return ("Z:\\" + value + "\0").encode("utf-16-le")

                for target in ("dir", "dir\\"):
                    handle, = call(0x1001, name(target), fs.result(0x100))
                    self.assertGreater(fs.integer(handle), 0)
                    self.assertNotEqual(call(0x1004, handle, b"x", fs.result(1))[0], fs.result(0))
                    self.assertEqual(call(0x1005, handle), (fs.result(0),))
                    for flags in (0, 0x10000, 0x20100):
                        self.assertLess(fs.integer(call(0x1001, name(target), fs.result(flags))[0]), 0)
                for target in ("link", "link/", "link/file", "dir/../", "../", "dir//",
                               "dir/file/", "pipe", "dir/\0file"):
                    self.assertLess(fs.integer(call(0x1010, name(target))[0]), 0)
                    self.assertLess(fs.integer(call(0x1001, name(target), fs.result(0x100))[0]), 0)
                self.assertLess(fs.integer(call(0x1001, name("dir/file/"), fs.result(0x20000))[0]), 0)
                self.assertEqual(item.read_bytes(), b"unchanged")
                self.assertFalse(backend.handles)
            finally:
                backend.close()

    def test_directory_and_rename(self):
        with tempfile.TemporaryDirectory() as root:
            backend = fs.Backend(root, "X", writable=True)
            try:
                def call(op, *args):
                    _, values = packet.decode(backend.dispatch(packet.encode(op, args)))
                    return fs.integer(values[0])

                def path(name):
                    return ("X:\\" + name + "\0").encode("utf-16-le")

                self.assertEqual(call(0x1007, path("dir")), 0)
                Path(root, "dir", "a").write_bytes(b"test")
                self.assertEqual(call(0x100b, path("dir\\a"), path("dir\\b")), 0)
                self.assertTrue(Path(root, "dir", "b").exists())
                self.assertEqual(call(0x100f, path("dir\\b")), 0)
                self.assertEqual(call(0x1008, path("dir")), 0)
            finally:
                backend.close()

    def test_write_explicit(self):
        with tempfile.TemporaryDirectory() as root:
            backend = fs.Backend(root, "X", writable=True)
            try:
                path = "X:\\sample\0".encode("utf-16-le")
                _, (handle,) = packet.decode(backend.dispatch(
                    packet.encode(0x1001, [path, fs.result(0x10000)])))
                _, values = packet.decode(backend.dispatch(
                    packet.encode(0x1004, [handle, b"abc", fs.result(3)])))
                self.assertEqual([fs.integer(x) for x in values], [0, 3])
            finally:
                backend.close()
            self.assertEqual(Path(root, "sample").read_bytes(), b"abc")


if __name__ == "__main__":
    unittest.main()
