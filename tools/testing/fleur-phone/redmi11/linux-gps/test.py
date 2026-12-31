import socket
import time
import unittest
from unittest.mock import patch
import controller
import engine
import waygps


class TestGPS(unittest.TestCase):
    def test_packet(self):
        lines = [b'$GNGGA,1,2,3*12',b'$GPRMC,4,5,6*34']
        self.assertEqual(engine.NMEA.findall(b'\1\0'+b'\r\n'.join(lines)+b'\0'),lines)
        self.assertEqual(engine.TO_HAL, waygps.HAL)
        self.assertEqual(engine.TO_MNL, waygps.CONTROL)

    @patch('controller.remember')
    @patch('controller.switch')
    @patch('controller.running')
    @patch('controller.snapshot')
    @patch('controller.blocked')
    def test_switch(self,blocked,state,opened,switch,remember):
        r = controller.Receiver()
        r.next_epo = time.monotonic()+60
        blocked.return_value=True
        self.assertEqual(r.command(b'on'), b'error')
        switch.assert_not_called()
        blocked.return_value=False
        state.return_value=b'off 0'
        opened.return_value=False
        self.assertEqual(r.command(b'on'), b'busy')
        switch.assert_called_once_with(True)
        state.return_value=b'on 0 | 100 0'
        opened.return_value=False
        self.assertEqual(r.command(b'status'), b'busy')
        opened.return_value=True
        self.assertEqual(r.command(b'status'), b'on')
        self.assertEqual(r.command(b'panel'), state.return_value)
        self.assertEqual(r.command(b'off'), b'off')
        switch.assert_called_with(False)
        remember.assert_called_with(False)

if __name__=='__main__':
    unittest.main()
