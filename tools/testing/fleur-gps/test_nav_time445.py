# SPDX-License-Identifier: GPL-2.0-only
import unittest

from nav_time445 import WEEK, TimeWindow, d2, d2_seconds, how


def parity(bits):
    register = 0
    for pos in range(10, -1, -1):
        feedback = ((bits >> pos) ^ (register >> 3)) & 1
        register = (register << 1) & 15
        if feedback:
            register ^= 3
    return register


def pair(data):
    return data << 8 | parity(data >> 11) << 4 | parity(data & 2047)


def sample(sow, sub, page=1, week=1006):
    part = sub << 8 | (sow >> 12)
    return (0x712 << 19 | part << 4 | parity(part),
            pair(((sow & 4095) << 10) | (page << 6)), pair(week << 5))


class TestNavTime(unittest.TestCase):
    def test_structure(self):
        self.assertEqual(d2(*sample(591015, 1)), (591015, 1, 1, 1006))
        self.assertEqual(d2(*sample(111, 1, 10)), (111, 1, 10, None))
        for bad in (sample(WEEK, 1), sample(0, 0), sample(0, 6),
                    sample(0, 1, 11), sample(20, 2)):
            self.assertIsNone(d2(*bad))
        for i in range(3):
            for bit in range(30):
                data = list(sample(117, 1))
                data[i] ^= 1 << bit
                if i == 0 and 15 <= bit < 19:
                    # Четыре резервных бита не входят в BCH или поля времени.
                    self.assertEqual(d2(*data), (117, 1, 1, 1006))
                else:
                    self.assertIsNone(d2(*data), (i, bit))

    def test_group(self):
        window = TimeWindow()
        for i in range(5):
            sow, sub, _, _ = d2(*sample(30, i + 1))
            stamp = d2_seconds(sow, sub)
            self.assertEqual(window.classify(stamp, stamp, stamp), 'candidate')
            self.assertEqual(window.classify(stamp, stamp + 0.01, stamp), 'simultaneous')
        self.assertEqual(window.classify(30, 210.6, 210.6), 'repeat')
        self.assertEqual(window.classify(30, 391.2, 391.2), 'repeat')
        self.assertEqual(window.classify(393, 393, 393), 'candidate')

    def test_week(self):
        window = TimeWindow()
        self.assertEqual(window.classify(WEEK - 1, 0, WEEK + 1), 'candidate')
        self.assertEqual(window.classify(0, 1, WEEK + 2), 'candidate')
        self.assertEqual(window.classify(0, WEEK + 1, WEEK * 2), 'candidate')
        self.assertEqual(window.classify(1, WEEK + 2, WEEK * 2 + 1, week=1), 'stale')
        self.assertEqual(window.classify(2, WEEK + 3, WEEK * 2 + 2, week=2), 'candidate')
        self.assertEqual(window.classify(0, 3, 0), 'invalid')
        self.assertEqual(window.classify(float('nan'), WEEK + 4, 0), 'invalid')
        self.assertEqual(window.classify(19, WEEK + 4, 0), 'stale')

    def test_realistic_intervals(self):
        window = TimeWindow()
        reference = 1094 * WEEK
        for sub in range(1, 6):
            stamp = d2_seconds(120, sub)
            self.assertEqual(window.classify(stamp, stamp, reference + 50000), 'stale')
            self.assertEqual(window.classify(stamp, stamp + .25, reference + 50000), 'simultaneous')
        self.assertEqual(window.classify(120, 300.6, reference + 50180.6), 'repeat')
        self.assertEqual(window.classify(50181, 301, reference + 50181), 'candidate')

    def test_how(self):
        self.assertEqual(how(0x8b0000, 5 << 2), 0)
        self.assertEqual(how(0x8b0000, 1 << 7 | 1 << 2), 6)
        self.assertIsNone(how(0, 5 << 2))
        self.assertIsNone(how(0x8b0000, 4 << 2))
        self.assertIsNone(how(0x8b0000, 100800 << 7 | 5 << 2))


if __name__ == '__main__':
    unittest.main()
