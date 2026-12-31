#!/usr/bin/env python3
import runpy
import struct
import tempfile
import unittest
from pathlib import Path

api = runpy.run_path(str(Path(__file__).with_name("preflight-dt.py")))


class PreflightTest(unittest.TestCase):
    def test_ranges_and_bounds(self):
        self.assertTrue(api["contained"](0x1010, 0x20, [(0x1000, 0x40)]))
        self.assertFalse(api["contained"](0x1010, 0x31, [(0x1000, 0x40)]))
        self.assertFalse(api["contained"](0x1000, 0, [(0x1000, 0x40)]))
        with self.assertRaises(ValueError):
            api["cells"](b"abc")

    def test_dt_with_disabled_clock(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def prop(path, data):
                dest = root / path
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)

            def be(*words):
                return struct.pack(">" + "I" * len(words), *words)

            prop("#address-cells", be(2))
            prop("#size-cells", be(2))
            prop("reserved-memory/#address-cells", be(2))
            prop("reserved-memory/#size-cells", be(2))
            prop("reserved-memory/ccci-tag/reg", be(0, 0x1000, 0, 0x10000))
            prop("chosen/ccci,modem_info_v2",
                 struct.pack("<QIiiiI4i", 0x1000, 0x100, 0, 3, 21, 1, 0, 0, 0, 0))
            prop("mddriver/status", b"disabled\0")
            prop("mddriver/clock-names", b"md-clock\0")
            prop("mddriver/clocks", be(42, 1))
            prop("clock/phandle", be(42))
            prop("clock/#clock-cells", be(1))
            prop("clock/status", b"disabled\0")
            result = api["inspect"](root)
            self.assertTrue(result["lk"]["in_reserved"])
            self.assertEqual(result["errors"], [])
            self.assertEqual(len(result["blockers"]), 2)
            self.assertEqual(result["clocks"][0]["args"], [1])


if __name__ == "__main__":
    unittest.main()
