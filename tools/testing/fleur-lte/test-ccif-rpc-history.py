#!/usr/bin/env python3
"""Проверка разбора истории CCIF."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location(
    "history", Path(__file__).with_name("ccif-rpc-history.py")
)
history = importlib.util.module_from_spec(spec)
spec.loader.exec_module(history)


class HistoryTest(unittest.TestCase):
    def test_latest_history_and_sequence(self):
        data = (
            b"dump rxq1 packet history, ptr=1\\n"
            b"00000000 00000044 80040020 00000000    107.000001\\n"
            b"dump txq1 packet history, ptr=1\\n"
            b"00000000 00000028 80040021 00000000    107.000002\\n"
            b"dump rxq1 packet history, ptr=2\\n"
            b"00000000 00000044 80050020 00000000    107.000003\\n"
        )
        groups = history.parse_history(data)
        self.assertEqual(groups["rxq1"], [(5, 68, 107.000003)])
        self.assertEqual(groups["txq1"], [(4, 40, 107.000002)])

    def test_control_channel_only_and_latest_snapshot(self):
        data = (
            b"dump rxq0 packet history, ptr=1\n"
            b"00000000 00000004 80000000 45584350    108.000001\n"
            b"00000001 00000044 80040020 00000000    108.000002\n"
        )
        self.assertEqual(history.parse_control_history(data)["rxq0"],
                         [(4, 0x45584350, 108.000001)])

    def test_journal_metadata_only(self):
        data = (
            b"[ 1.000001] kernel: [ccci1/fsm]send runtime data 0\n"
            b"[ 2.000002] kernel: fleur-ccci: FS request op=0x1001 len=44\n"
            b"[ 3.000003] kernel: fleur-ccci: RPC request op=0x4002 index=0 args=2\n"
            b"[ 4.000004] kernel: fleur-ccci: RPC response op=0x4002 len=40 queued\n"
            b"[ 5.000005] kernel: [ccci1/fsm]MD_BOOT_HS2_FAIL!\n"
            b"[ 6.000006] kernel: unrelated private payload\n"
            b"[ 7.000007] kernel: fleur-ccci: FS request len=16\n"
        )
        self.assertEqual(history.parse_journal_events(data), [
            (1.000001, "runtime sent"),
            (2.000002, "FS request op=0x1001 len=44"),
            (3.000003, "RPC request op=0x4002"),
            (4.000004, "RPC response op=0x4002"),
            (5.000005, "HS2 timeout"),
            (7.000007, "FS request len=16"),
        ])

    def test_empty(self):
        self.assertEqual(history.parse_history(b""), {})


if __name__ == "__main__":
    unittest.main()
