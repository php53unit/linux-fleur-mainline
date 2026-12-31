#!/usr/bin/env python3
"""Проверить обрамление CCCI FS без устройства."""
from contextlib import redirect_stdout
import importlib.util
import io
import socket
import struct
from types import SimpleNamespace
from unittest.mock import patch
import tempfile
import threading
from pathlib import Path
import unittest

import ccci_fs_packet as packet
from ccci_fs_backend import Backend, integer, result

spec = importlib.util.spec_from_file_location(
    "service", Path(__file__).with_name("fleur-ccci-fs-service.py"))
service = importlib.util.module_from_spec(spec)
spec.loader.exec_module(service)


class FrameTest(unittest.TestCase):
    def test_response(self):
        payload = packet.encode(0x1005, [b"test"])
        request = service.HEADER.pack(0, 16 + len(payload), 0x8000000e, 3) + payload
        response, = service.Transport(lambda data: data).feed(request)
        self.assertEqual(service.HEADER.unpack_from(response), (0, len(response), 15, 3))
        self.assertEqual(response[16:], payload)

    def test_stock_header_flags(self):
        payload = packet.encode(0x1005, [])
        frame = service.HEADER.pack(0x40000012, 16 + len(payload), 14, 4) + payload
        response, = service.Transport(lambda data: data).feed(frame)
        self.assertEqual(service.HEADER.unpack_from(response),
                         (0x12, len(response), 15, 4))

    def test_interleaved_requests(self):
        calls = []
        t = service.Transport(lambda data: calls.append(data) or data)
        pairs = []
        for i in range(5):
            payload = packet.encode(0x1004, [result(i), bytes([i]) * 4000, result(4000)])
            first, last = service.frames(3, i, payload, 14)
            self.assertEqual(t.feed(first), ())
            pairs.append((last, payload))
        self.assertFalse(calls)
        for last, payload in reversed(pairs):
            a, b = t.feed(last)
            self.assertEqual(a[16:] + b[20:], payload)
            self.assertEqual(service.HEADER.unpack_from(a)[0], 0x80000003)
            self.assertEqual(service.HEADER.unpack_from(b)[0], 3)
            self.assertEqual(calls[-1], payload)
        self.assertEqual(len(calls), 5)

    def test_mismatched_fragment(self):
        t = service.Transport(lambda data: self.fail("частичная операция"))
        for offset in (0, 16):
            frame = service.HEADER.pack(0x80000000, 24, 14, 0) + packet.encode(0x1004, [])
            t.feed(frame)
            bad = bytearray(frame)
            bad[offset] ^= 1
            with self.assertRaises(ValueError):
                t.feed(bad)
        with self.assertRaises(ValueError):
            for _ in range(5):
                t.feed(service.HEADER.pack(0x80000000, 3476, 14, 2) + bytes(3460))

    def test_large_io(self):
        with tempfile.TemporaryDirectory() as root:
            backend = Backend(root, "Z", writable=True)
            try:
                t = service.Transport(backend.dispatch)
                data = bytes(range(256)) * 64

                def call(op, *args):
                    request = packet.encode(op, args)
                    pieces = list(service.frames(0, 1, request, 14))
                    for piece in pieces[:-1]:
                        self.assertEqual(t.feed(piece), ())
                        self.assertEqual(Path(root, "t").stat().st_size, 0)
                    responses = t.feed(pieces[-1])
                    self.assertTrue(all(len(f) <= 3476 for f in responses))
                    body = responses[0][16:20] + b"".join(f[20:] for f in responses)
                    return packet.decode(body)[1]

                path = "Z:\\t\0".encode("utf-16-le")
                handle, = call(0x1001, path, result(0x10000))
                self.assertEqual(call(0x1004, handle, data, result(len(data))),
                                 (result(0), result(len(data))))
                self.assertEqual(call(0x1002, handle, result(0), result(0)), (result(0),))
                self.assertEqual(call(0x1003, handle, result(len(data))),
                                 (result(0), result(len(data)), data))
            finally:
                backend.close()

    def test_disk_info_first_request(self):
        # С телефона известны заголовок, код и длины. Значения аргументов синтетические.
        frame = bytes.fromhex(
            "00000000 2c000000 0e000000 00000000 0e100000 02000000 "
            "08000000 5a003a00 5c000000 04000000 00000000")
        expected = bytes.fromhex(
            "00000000 78000000 0f000000 00000000 0e10ffff 02000000 "
            "04000000 00000000 54000000")
        with tempfile.TemporaryDirectory() as root:
            for drive in "ZXYV":
                Path(root, drive).mkdir()
            backend = Backend(root, None)
            try:
                transport = service.Transport(backend.dispatch)
                info = SimpleNamespace(f_bsize=4096, f_blocks=12345)
                with patch("os.fstatvfs", return_value=info) as statfs:
                    response, = transport.feed(frame)
                    statfs.assert_called_once_with(backend.roots["Z"])
                    self.assertEqual(len(response), 120)
                    self.assertEqual(response, expected + bytes(48) +
                                     struct.pack("<5I", 512, 8, 12345, 0, 512) + bytes(16))
                    for drive in "ZXYVQ":
                        payload = packet.encode(0x101b, [result(ord(drive))])
                        _, values = packet.decode(backend.dispatch(payload))
                        self.assertEqual(values, (result(-4 if drive == "Q" else 4096),))
                with patch("os.fstatvfs", side_effect=OSError):
                    response, = transport.feed(frame)
                    self.assertEqual(len(response), 120)
                    self.assertEqual(packet.decode(response[16:]),
                                     (0xffff100e, (result(-1), bytes(84))))
            finally:
                backend.close()

    def test_boot_directory_frames(self):
        # Сняты только коды и длины запросов. Пути и флаги синтетические.
        with tempfile.TemporaryDirectory() as root:
            Path(root, "sampl", "testfold").mkdir(parents=True)
            backend = Backend(root, "Z")
            try:
                transport = service.Transport(backend.dispatch)

                def call(op, args, length):
                    payload = packet.encode(op, args)
                    request, = service.frames(0, 0, payload, 14)
                    self.assertEqual(len(request), length)
                    response, = transport.feed(request)
                    self.assertEqual(service.HEADER.unpack_from(response), (0, 32, 15, 0))
                    code, (value,) = packet.decode(response[16:])
                    self.assertEqual(code, 0xffff0000 | op)
                    return integer(value)

                folder = "Z:\\sampl\\testfold\\\0".encode("utf-16-le")
                parent = "Z:\\sampl\0".encode("utf-16-le")
                self.assertEqual((len(folder), len(parent)), (38, 18))
                self.assertEqual(call(0x1010, [folder], 68), 0x10)
                handle = call(0x1001, [parent, result(0x100)], 56)
                self.assertGreater(handle, 0)
                self.assertEqual(call(0x1005, [result(handle)], 32), 0)
            finally:
                backend.close()

    def test_cmpt_frames(self):
        with tempfile.TemporaryDirectory() as root:
            name = "x" * 23
            path = ("Z:\\" + name + "\0").encode("utf-16-le")
            args = struct.pack("<10I", 31, 0, 0, 0x100, 0, 0, 0, 0, 16384, 0)
            self.assertEqual((len(path), len(args)), (54, 40))
            backend = Backend(root, "Z")
            self.addCleanup(backend.close)
            transport = service.Transport(backend.dispatch, trace=True)
            request, = service.frames(0, 2, packet.encode(0x1022, (path, args)), 14)
            self.assertEqual(len(request), 128)
            log = io.StringIO()
            with redirect_stdout(log):
                failure, = transport.feed(request)
                self.assertEqual(len(failure), 56)
                self.assertEqual(packet.decode(failure[16:]), (0xffff1022,
                                 (struct.pack("<Ii", 0, -9), bytes(4), bytes(4), b"")))
                Path(root, name).write_bytes(b"abc")
                short, = transport.feed(request)
                self.assertEqual(short[16:], struct.pack("<10I", 0xffff1022, 4, 8, 31, 0,
                                                          4, 3, 4, 3, 3) + b"abc\0")
                data = bytes(range(256)) * 64
                Path(root, name).write_bytes(data)
                frames = tuple(transport.feed(request))
                self.assertEqual(len(frames), 5)
                for i, frame in enumerate(frames):
                    self.assertLessEqual(len(frame), service.MAX_FRAME)
                    flags = service.MORE if i < len(frames) - 1 else 0
                    self.assertEqual(service.HEADER.unpack_from(frame), (flags, len(frame), 15, 2))
                    self.assertEqual(frame[16:20], struct.pack("<I", 0xffff1022))
                payload = frames[0][16:20] + b"".join(frame[20:] for frame in frames)
                self.assertEqual(packet.decode(payload), (0xffff1022,
                                 (struct.pack("<Ii", 31, 0), result(16384), result(16384), data)))
            self.assertIn("error=-9 done=0x0", log.getvalue())
            self.assertIn("done=0x1f bytes=16384", log.getvalue())
            self.assertNotIn(name, log.getvalue())
            self.assertNotIn("abc", log.getvalue())
            self.assertFalse(backend.handles)

    def test_cmpt_path_trace(self):
        with tempfile.TemporaryDirectory() as root:
            backend = Backend(root, "Z", writable=True)
            self.addCleanup(backend.close)
            transport = service.Transport(backend.dispatch, True, backend.roots)
            control = struct.pack("<10I", 31, 0, 0, 0x100, 0, 0, 0, 0, 64, 0)
            for name, shape in (("Q:\\sensitive", "unmapped-drive"),
                                ("Z:\\\\hidden01", "empty-component"),
                                ("Z:\\hidden01\0", "nul")):
                path = (name + "\0").encode("utf-16-le")
                self.assertEqual(len(path), 26)
                log = io.StringIO()
                with redirect_stdout(log):
                    for op, args in ((0x1022, [path, control]), (0x100f, [path]),
                                     (0x1001, [path, result(0x10000)])):
                        request, = service.frames(0, 0, packet.encode(op, args), 14)
                        response, = transport.feed(request)
                        _, fields = packet.decode(response[16:])
                        if op == 0x1022:
                            self.assertEqual(fields, (struct.pack("<Ii", 0, -18),
                                                     bytes(4), bytes(4), b""))
                        else:
                            self.assertEqual(fields, (result(-1),))
                self.assertEqual(log.getvalue().count("path_shape=" + shape), 3)
                self.assertNotIn("hidden", log.getvalue())
                self.assertNotIn("sensitive", log.getvalue())
                self.assertFalse(list(Path(root).iterdir()))

    def test_fleur_path_shape(self):
        with tempfile.TemporaryDirectory() as root:
            for drive in "ZXYV":
                Path(root, drive).mkdir()
            backend = Backend(root, None, writable=True)
            self.addCleanup(backend.close)
            transport = service.Transport(backend.dispatch, True, backend.roots)
            trace = io.StringIO()

            def call(op, name, *args):
                path = name.encode("utf-16-le")
                frame, = service.frames(0, 0, packet.encode(op, (path, *args)), 14)
                with redirect_stdout(trace):
                    answer, = transport.feed(frame)
                return packet.decode(answer[16:])[1]

            control = struct.pack("<10I", 31, 0, 0, 0x100, 0, 0, 0, 0, 64, 0)
            for name in ("Z:\\\\hidden01\0", "Z:\\hidden01\0\0"):
                self.assertEqual(len(name.encode("utf-16-le")), 26)
                handle, = call(0x1001, name, result(0x10000))
                self.assertGreater(integer(handle), 0)
                payload = bytes(range(64))
                _, fields = packet.decode(backend.dispatch(
                    packet.encode(0x1004, (handle, payload, result(64)))))
                self.assertEqual(fields, (result(0), result(64)))
                backend.close_handles()
                self.assertEqual(call(0x1022, name, control),
                                 (struct.pack("<Ii", 31, 0), result(64), result(64), payload))
                self.assertEqual(call(0x100f, name), (result(0),))
            Path(root, "Z", "link").symlink_to(Path(root, "X"))
            for name in ("Z:\\\\..\\test", "Z:/foo//../test", "Z:\\foo\0bar",
                         "Z:\\\\link\\test", "Z:\\\\", "Q:\\sensitive\0", "Z:relative"):
                self.assertLess(integer(call(0x1001, name, result(0x10000))[0]), 0)
            self.assertFalse(list(Path(root, "X").iterdir()))
            self.assertFalse(backend.handles)
            self.assertIn("path_shape=nul disk_index=0 padding=1", trace.getvalue())
            self.assertIn("path_shape=empty-component disk_index=0 after_root=1", trace.getvalue())
            self.assertIn("path_shape=unmapped-drive disk_index=9", trace.getvalue())
            self.assertNotIn("hidden01", trace.getvalue())
            self.assertNotIn("sensitive", trace.getvalue())

    def test_find_frames(self):
        with tempfile.TemporaryDirectory() as root:
            for d in "ZXYV":
                Path(root, d).mkdir()
            Path(root, "X", "sample").write_bytes(b"abc")
            backend = Backend(root, None)
            self.addCleanup(backend.close)
            transport = service.Transport(backend.dispatch, True, backend.roots)
            pattern = "X:\\\\*\0".encode("utf-16-le")
            self.assertEqual(len(pattern), 12)
            log = io.StringIO()

            def call(op, *args):
                request, = service.frames(0, 3, packet.encode(op, args), 14)
                with redirect_stdout(log):
                    response, = transport.feed(request)
                self.assertEqual(service.HEADER.unpack_from(response), (0, len(response), 15, 3))
                code, values = packet.decode(response[16:])
                self.assertEqual(code, 0xffff0000 | op)
                return values

            h, record, name = call(0x1012, pattern, b"\0", b"\x10", result(256))
            self.assertGreater(integer(h), 0)
            self.assertEqual((len(record), name), (52, "sample\0".encode("utf-16-le")))
            self.assertEqual(call(0x1013, h, result(256)), (result(-6), bytes(52), b""))
            self.assertEqual(call(0x1014, h), (result(0),))
            self.assertNotIn("sample", log.getvalue())
            self.assertIn("record=52 name_bytes=14", log.getvalue())

    def test_transport_and_backend(self):
        with tempfile.TemporaryDirectory() as root:
            Path(root, "sample").write_bytes(b"abc")
            backend = Backend(root, "X")
            client, server = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
            worker = threading.Thread(target=service.serve_fd, args=(server.fileno(), backend))
            worker.start()
            try:
                def call(op, *args):
                    payload = packet.encode(op, args)
                    client.send(service.HEADER.pack(0, 16 + len(payload), 14, 4) + payload)
                    frame = client.recv(service.MAX_FRAME)
                    self.assertEqual(service.HEADER.unpack_from(frame), (0, len(frame), 15, 4))
                    return packet.decode(frame[16:])[1]

                path = "X:\\sample\0".encode("utf-16-le")
                handle, = call(0x1001, path, result(0x100))
                status, size, data = call(0x1003, handle, result(3))
                self.assertEqual((integer(status), integer(size), data), (0, 3, b"abc"))
                self.assertEqual(integer(call(0x1005, handle)[0]), 0)
            finally:
                client.close()
                worker.join(timeout=2)
                server.close()
                backend.close()
            self.assertFalse(worker.is_alive())

    def test_reject(self):
        payload = packet.encode(0x1005, [])
        for header in ((0, 24, 14, 5), (0, 23, 14, 0), (0, 24, 15, 0)):
            with self.assertRaises(ValueError):
                service.Transport(lambda x: x).feed(service.HEADER.pack(*header) + payload)


if __name__ == "__main__":
    unittest.main()
