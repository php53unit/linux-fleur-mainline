# SPDX-License-Identifier: GPL-3.0-or-later
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import receiver as r
import viewer as v


class Cases(unittest.TestCase):
    def test_status(self):
        with patch.object(r, 'snapshot', return_value=b'on 77') as read, patch.object(r, 'run') as run:
            self.assertEqual(r.command(b'status'), b'on')
            self.assertEqual(r.command(b'view'), b'on 77')
            self.assertEqual(r.command(b'on'), b'on')
            self.assertEqual(r.command(b'on --user'), b'error')
            run.assert_not_called()
            self.assertEqual(read.call_count, 3)

    def test_panel(self):
        for old, extra in [(b'on 5', b' | 1234 0'), (b'on 9 1 2 3', b' | 2300 12345'),
                           (b'on 44', b''), (b'off 0', b'')]:
            with patch.object(r, 'snapshot', return_value=old + extra):
                self.assertEqual(r.command(b'panel'), old + extra)
                self.assertEqual(r.command(b'view'), old)
                self.assertEqual(r.command(b'status'), old.split()[0])

    def test_fix_times(self):
        clock = time.strftime('%H:%M:%S', time.localtime(1798279292))
        self.assertEqual(v.fix_times(['393676','1798279292']), ('6 мин 34 с', clock))
        self.assertEqual(v.fix_times(['59999','0']), ('59 с', '—'))
        self.assertEqual(v.fix_times(['59999','1798279292']), ('1 мин 0 с', clock))
        for bad in ([], ['12'], ['x','3'], ['-1','0'], ['9'*40,'0']):
            self.assertEqual(v.fix_times(bad), ('—','—'))

    def test_enable(self):
        pkg = b'userId=10126\nandroid.permission.ACCESS_FINE_LOCATION: granted=true'
        for state, uid, perm, gps, expected in [
                (b'RUNNING', 10126, pkg, b'true', b'on'),
                (b'FROZEN', 10126, pkg, b'true', b'on'),
                (b'STOPPED', 10126, pkg, b'true', b'missing'),
                (b'RUNNING', 10125, pkg, b'true', b'denied'),
                (b'RUNNING', 10126, pkg[:-4]+b'false', b'true', b'denied'),
                (b'RUNNING', 10126, pkg, b'false', b'denied')]:
            with patch.object(r, 'run', return_value=state), patch.object(r, 'os') as os, \
                    patch.object(r, 'snapshot', side_effect=[b'off 0', b'on 0']), \
                    patch.object(r, 'android', side_effect=[b'1', perm, gps, b'']) as a:
                os.stat.return_value.st_uid = uid
                self.assertEqual(r.command(b'on'), expected)
                calls = [c.args for c in a.call_args_list if c.args[:2] == ('cmd', 'activity')]
                self.assertEqual(calls, [('cmd', 'activity', 'start-foreground-service', '--user', '0',
                                           '-n', r.COMPONENT)] if expected == b'on' else [])

    def test_stop(self):
        with patch.object(r, 'run', return_value=b'RUNNING'), patch.object(r, 'android') as a, \
                patch.object(r, 'snapshot', return_value=b'off 0'):
            self.assertEqual(r.command(b'off'), b'off')
            a.assert_called_once_with('cmd', 'activity', 'stopservice', '--user', '0', '-n', r.COMPONENT, stop=True)

    def test_fail(self):
        with patch.object(r, 'snapshot', side_effect=OSError()):
            self.assertEqual(r.command(b'view'), b'error')
        with patch.object(r, 'run', side_effect=r.subprocess.TimeoutExpired('test', 2)):
            self.assertEqual(r.command(b'off'), b'error')
        with patch.object(r, 'run', return_value=b'RUNNING'), patch.object(r, 'android'), \
                patch.object(r.time, 'sleep'), patch.object(r, 'snapshot', return_value=b'on 0'):
            self.assertEqual(r.command(b'off'), b'error')

    def test_freeze(self):
        w = r.Watch()
        with patch.object(r, 'OWNER') as owner, patch.object(r, 'EVENTS') as ev, \
                patch.object(r, 'snapshot', return_value=b'on 0') as snap, patch.object(r, 'run') as run:
            owner.read_text.return_value = 'opened=1 busy=0'
            ev.read_text.return_value = 'populated 1\nfrozen 1'
            self.assertEqual(w.check(b'off 0'), b'off 0')
            ev.read_text.assert_not_called()
            self.assertEqual(w.check(b'on 0'), b'on 0')
            run.assert_called_once_with('/usr/bin/waydroid', 'container', 'unfreeze')
            snap.return_value = b'off 0'
            w.check(b'on 123')
            self.assertEqual(run.call_count, 1)
            owner.read_text.return_value = 'opened=0 busy=0'
            self.assertEqual(w.check(b'on 123'), b'error')
            self.assertEqual(w.check(b'off 0'), b'off 0')
            self.assertEqual(w.check(b'on 0'), b'on 0')
            w.started -= 21
            self.assertEqual(w.check(b'on 0'), b'error')
            run.assert_called_once()

    def test_accel(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            scp = path/'status'
            scp.write_bytes(b'disabled\x00')
            self.assertEqual(v.accelerometer(path,scp), ('SCP отключён в ядре',None))
            dev = path/'iio:device0'
            dev.mkdir()
            (dev/'name').write_text('model')
            for key, value in zip('xyz', ['-10','0','981']):
                (dev/f'in_accel_{key}_raw').write_text(value)
            self.assertIsNone(v.accelerometer(path,scp)[1])
            (dev/'in_accel_scale').write_text('0.01')
            self.assertEqual(v.accelerometer(path,scp), ('model',[-.1,0,9.81]))


def pump():
    stop = time.monotonic()+.12
    while time.monotonic() < stop:
        while v.Gtk.events_pending():
            v.Gtk.main_iteration()
        time.sleep(.003)


def gui():
    for mode in ('gps','accel'):
        with patch.object(v.Viewer,'update',return_value=True):
            win = v.Viewer(None,mode)
            screen = v.Gtk.OffscreenWindow()
            box = v.Gtk.Box(orientation=v.Gtk.Orientation.VERTICAL)
            box.get_style_context().add_class('background')
            screen.add(box)
            title = win.get_titlebar()
            win.set_titlebar(None)
            box.pack_start(title,False,False,0)
            child = win.get_child()
            win.remove(child)
            box.pack_start(child,True,True,0)
            screen.set_default_size(320,510)
            screen.show_all()
            for width in (320,360,768,1024,1440):
                screen.set_size_request(width,510)
                screen.resize(width,510)
                for state in ([['busy'],['missing'],['denied'],['error'],['on','120','-1.500000','2.250000','7'],['on','0'],['off','0']]
                              if mode=='gps' else [('IIO',[-3.,0.,9.81]), ('SCP отключён в ядре',None)]):
                    win.render(state)
                    pump()
                    assert screen.get_allocated_width() == width
                    assert child.get_allocated_height() > 400, (screen.get_allocated_height(), child.get_allocated_height())
                    assert all(row.get_allocated_width() >= row.get_preferred_width()[0] for row in win.rows)
                if width==320:
                    screen.get_pixbuf().savev(mode+'.png','png',[],[])
                if mode == 'gps':
                    for sample, elapsed, wall, name in [
                            (['on','1024'], '76543','0','waiting'),
                            (['on','55025','-1.500000','2.250000','7'], '393676','1798279292','fixed'),
                            (['on','91333'], '393676','1798279292','lost')]:
                        win.render(sample + ['|', elapsed, wall])
                        pump()
                        texts = [w.get_text() for w in win.rows]
                        assert texts[2:4] == list(v.fix_times([elapsed, wall]))
                        assert (texts[4] != '—') == (name == 'fixed')
                        assert screen.get_allocated_width() == width
                        for value in win.rows:
                            key = value.get_parent().get_children()[0]
                            assert key.get_allocation().x + key.get_allocated_width() <= value.get_allocation().x
                            assert value.get_allocated_width() >= value.get_preferred_width()[0]
                        if width == 320:
                            screen.get_pixbuf().savev('gps-'+name+'.png','png',[],[])
                    win.render(['off','0'])
                    assert all(w.get_text() == '—' for w in win.rows)
            screen.destroy()
            win.destroy()
    print('GTK 320/360/768/1024/1440 OK')


if __name__=='__main__':
    import sys
    if '--gtk' in sys.argv:
        gui()
    else:
        unittest.main()
