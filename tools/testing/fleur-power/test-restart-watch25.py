#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

watch = runpy.run_path(str(Path(__file__).with_name('restart-watch25.py')))


class Watch(unittest.TestCase):
    def test_filter(self):
        code = watch['category']
        for text, tag in ((b'PM: suspend entry', 'pm'), (b'Kernel panic - reason', 'panic'),
                          (b'watchdog expired', 'wdt'), (b'EXT4-fs error', 'disk'),
                          (b'no failure', None), (b'longitude latitude', None)):
            self.assertEqual(code(b'3,2,1,-;'+text), tag)
        self.assertIsNone(code(b'14,2,1,-;Kernel panic'))

    def test_window(self):
        ok = watch['allowed']
        self.assertTrue(ok(100, 101, 1))
        self.assertTrue(ok(100, 86499, 0))
        for x in [(100, 86500, 0), (100, 99, 0), (100, 101, 86400), (-999, 1, 0)]:
            self.assertFalse(ok(*x))

    def test_append_limit(self):
        with TemporaryDirectory() as d:
            path = Path(d)/'events'
            write = watch['append']
            for _ in range(2):
                with path.open('ab') as f:
                    self.assertTrue(write(f, 'start'))
            self.assertEqual(path.read_bytes().count(b'start'), 2)
            with path.open('ab') as f, patch.dict(write.__globals__, LIMIT=path.stat().st_size+1):
                self.assertFalse(write(f, 'sample', 42))
            self.assertNotIn(b'sample', path.read_bytes())

    def test_loop(self):
        main = watch['main']
        with TemporaryDirectory() as d:
            root = Path(d)
            (root/'start').write_text('100')
            original = watch['read']
            def read(p):
                if p == '/proc/cmdline':
                    return 'androidboot.slot_suffix=_a androidboot.bootreason=unknown-private'
                return original(p)
            with patch.dict(main.__globals__, ROOT=root, read=read, collect=lambda: (1,2)), \
                 patch('pathlib.Path.read_bytes', return_value=b'xiaomi,miel\0'), \
                 patch('os.uname') as info, patch('os.open', side_effect=PermissionError), \
                 patch('signal.signal'), patch('time.sleep'), patch('time.time', side_effect=[101,101,101,101,101,86500,86500]):
                info.return_value.version='#18 test'
                main()
            log = (root/'events').read_text()
            self.assertTrue('expired' in log and 'sample' in log and 'start' in log)
            self.assertNotIn('unknown-private',log)
            self.assertFalse((root/'start').exists())
            self.assertEqual((root/'done').read_text(), '100')


if __name__ == '__main__':
    unittest.main()
