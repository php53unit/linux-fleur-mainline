# SPDX-License-Identifier: GPL-2.0-only
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import receiver as gps
import restore


class PreferenceTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        for name in ('PREF', 'OWNER', 'EVENTS'):
            item = patch.object(gps, name, Path(root.name) / name)
            item.start()
            self.addCleanup(item.stop)
        gps.EVENTS.write_text('frozen 0')
        gps.OWNER.write_text('opened=0 busy=0')
        self.watch = gps.Watch()

    def test_save_and_cancel(self):
        with patch.object(gps, 'snapshot', return_value=b'off 0'), patch.object(gps, 'switch', return_value=b'on'):
            self.assertEqual(gps.command(b'on', self.watch), b'on')
            self.assertFalse(gps.enabled())
        self.watch.check(b'on 0')
        self.assertFalse(gps.enabled())
        gps.OWNER.write_text('opened=1 busy=0')
        self.watch.check(b'on 0')
        self.assertEqual(gps.PREF.read_bytes(), b'1\n')
        self.assertEqual(gps.PREF.stat().st_mode & 0o777, 0o600)
        self.assertTrue(gps.enabled())
        with patch.object(gps, 'switch', return_value=b'off'):
            self.assertEqual(gps.command(b'off', self.watch), b'off')
        self.assertFalse(gps.enabled())
        self.assertEqual(gps.command(b'restore', gps.Watch()), b'off')

    def test_default_denied(self):
        with patch.object(gps, 'run') as launch:
            self.assertEqual(gps.command(b'restore', self.watch), b'off')
            for bad in (b'', b'1', b'1\n0', b'0\n', b'true'):
                gps.PREF.write_bytes(bad)
                self.assertEqual(gps.command(b'restore', self.watch), b'off')
            launch.assert_not_called()

    def test_revoked(self):
        gps.remember(True)
        with patch.object(gps, 'network_ready', return_value=True), \
                patch.object(gps, 'snapshot', return_value=b'off 0'), \
                patch.object(gps, 'switch', return_value=b'denied') as toggle:
            self.assertEqual(gps.command(b'restore', self.watch), b'denied')
            toggle.assert_called_once_with(True, restore=True)
            self.assertFalse(gps.enabled())

    def test_gates(self):
        gps.remember(True)
        with patch.object(gps, 'run', side_effect=OSError()), patch.object(gps, 'switch') as toggle:
            self.assertEqual(gps.command(b'restore', self.watch), b'busy')
            toggle.assert_not_called()
        with patch.object(gps, 'run', return_value=b'RUNNING'), \
                patch.object(gps, 'snapshot', return_value=b'off 0'), \
                patch.object(gps, 'android', side_effect=[b'1', b'stopped']):
            self.assertEqual(gps.command(b'restore', self.watch), b'busy')
        self.assertTrue(gps.enabled())

    def test_shutdown_keeps_preference(self):
        gps.remember(True)
        with patch.object(gps, 'run', return_value=b'stopping'), \
                patch.object(gps, 'snapshot', return_value=b'on 120'), \
                patch.object(gps, 'switch', return_value=b'off') as toggle, \
                patch.object(gps, 'OWNER') as owner, patch.object(gps.time, 'sleep') as sleep:
            owner.read_text.side_effect = ['opened=1 busy=0', 'opened=0 busy=1', 'opened=0 busy=0']
            gps.shutdown()
            toggle.assert_called_once_with(False)
            self.assertEqual(sleep.call_count, 2)
            self.assertTrue(gps.enabled())

    def test_shutdown_skips_restart_and_inactive(self):
        for state, enabled, data in [(b'running', True, b'on 5'), (b'degraded', True, b'on 5'),
                                     (b'stopping', False, b'on 5'), (b'stopping', True, b'off 0')]:
            gps.remember(enabled)
            with patch.object(gps, 'run', return_value=state), \
                    patch.object(gps, 'snapshot', return_value=data), patch.object(gps, 'switch') as toggle:
                gps.shutdown()
                toggle.assert_not_called()
                self.assertEqual(gps.enabled(), enabled)

    def test_shutdown_other_client_or_failed_stop(self):
        gps.remember(True)
        gps.OWNER.write_text('opened=1 busy=0')
        with patch.object(gps, 'run', return_value=b'stopping'), \
                patch.object(gps, 'snapshot', return_value=b'on 5'), \
                patch.object(gps, 'switch', side_effect=[b'off', b'error', OSError()]) as toggle, \
                patch.object(gps.time, 'sleep') as sleep:
            for _ in range(3):
                gps.shutdown()
            self.assertEqual(toggle.call_count, 3)
            self.assertEqual(sleep.call_count, 30)
            self.assertTrue(gps.enabled())

    def test_epo_only_while_open(self):
        with patch.object(gps, 'run') as start:
            self.watch.refresh_epo(10)
            start.assert_not_called()
            self.watch.opened = True
            self.watch.refresh_epo(12)
            self.watch.refresh_epo(13)
            self.assertEqual(start.call_count, 1)
            self.watch.refresh_epo(912)
            self.assertEqual(start.call_count, 2)
            self.watch.failed = True
            self.watch.refresh_epo(1812)
            self.assertEqual(start.call_count, 2)
            self.watch.check(b'off 0')
            self.watch.refresh_epo(1813)
            self.assertEqual(start.call_count, 2)

    def test_session(self):
        for replies, starts, status in [
                ([b'off'], 0, 0), ([b'busy', b'off'], 0, 0),
                ([b'missing', b'missing', b'busy', b'on'], 1, 0),
                ([TimeoutError(), b'missing', TimeoutError(), b'missing', b'on'], 1, 0),
                ([TimeoutError(), b'off'], 0, 0), ([TimeoutError(), b'denied'], 0, 0),
                ([TimeoutError()] * 60, 0, 1),
                ([b'missing', b'off'], 1, 0), ([b'busy'] * 60, 0, 1),
                ([b'missing', b'denied'], 1, 0), ([b'error'], 0, 1)]:
            with patch.object(restore, 'request', side_effect=replies), \
                    patch.object(restore, 'start_session', return_value=True) as start, \
                    patch.object(restore.time, 'sleep'):
                self.assertEqual(restore.restore(), status)
                self.assertEqual(start.call_count, starts)


if __name__ == '__main__':
    unittest.main()
