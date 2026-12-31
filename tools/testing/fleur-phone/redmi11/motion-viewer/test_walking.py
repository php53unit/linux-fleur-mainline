from math import cos, hypot, pi, sin
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

import cairo

from application import Track
from domain import G, ZERO, rotate
import magnetometer as mag
import motion_cache
import scene
import storage
from walking import Walk, detect_steps, direction


def sample(tr, a=G, gyro=ZERO):
    t = len(tr.times)*20_000_000
    tr.append(t,t,(0,0,a) if a is not None else None,gyro)


def walking(steps=8,period=25,gyro=ZERO):
    tr = Track()
    for _ in range(50):
        sample(tr)
    for i in range(steps*period):
        sample(tr,G+2*sin(2*pi*i/period),gyro)
    return tr


def no_field(t):
    return None


class Steps(unittest.TestCase):
    def test_stationary_short_and_steady(self):
        for count in (0,1,3,4,8,100):
            tr = walking(count)
            for _ in range(50):
                sample(tr)
            self.assertEqual(len(tr.finish().steps),count if count>=4 else 0)
        self.assertIsNone(detect_steps(tr.times,tr.values,tr.flags,lambda:True))

    def test_changing_cadence(self):
        tr = walking(6,45)
        for i in range(6*23):
            sample(tr,G+2*sin(2*pi*i/23))
        steps = tr.finish().steps
        self.assertEqual(len(steps),12)
        self.assertEqual(list(steps),sorted(set(steps)))

    def test_interruption(self):
        tr = walking()
        sample(tr,None)
        for i in range(6*25):
            sample(tr,G+2*sin(2*pi*i/25))
        walk = Walk(tr.finish(),no_field)
        self.assertEqual(len(walk.legs),2)
        self.assertEqual(len(walk.times),14)
        self.assertEqual(walk.at(0),(0,None,0))
        self.assertEqual(walk.at(tr.duration)[2],6)

    def test_turn_and_displacement(self):
        tr = walking().finish()
        for i in tr.steps[4:]:
            tr.values[7*i],tr.values[7*i+3] = cos(pi/4),sin(pi/4)
        walk = Walk(tr,no_field)
        count,leg,n = walk.at(tr.duration)
        self.assertEqual((count,n,leg.source),(8,8,'relative'))
        x,y = leg.points[n]
        self.assertAlmostEqual(x,-4.,places=5)
        self.assertAlmostEqual(y,4.,places=5)
        self.assertLess(hypot(x,y),count)
        self.assertEqual(walk.at(walk.times[1])[0],2)
        self.assertFalse(walk.ended(tr.duration,count))
        self.assertTrue(walk.ended(tr.duration+2,count))

    def test_window_with_two_legs_and_pause(self):
        tr = walking()
        for _ in range(75):
            sample(tr)
        for i in range(6*25):
            sample(tr,G+2*sin(2*pi*i/25))
        walk = tr.walk = Walk(tr.finish(),no_field)
        times = walk.times
        window = times[6],times[10]
        self.assertEqual(scene.step_parts(walk,window),[(walk.legs[0],7,8),(walk.legs[1],1,3)])
        self.assertFalse(scene.step_parts(walk,(times[7]+.01,times[8]-.01)))
        self.assertEqual(scene.step_parts(walk,(times[9],times[9])),[(walk.legs[1],2,2)])
        cam = scene.Camera()
        cam.yaw,cam.pitch,cam.zoom = 1.2,.7,1.4
        cr = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32,320,160))
        for t,visible in ((times[0],0),(times[7],1),(times[9],1),(times[-1],0)):
            with patch('scene.phone') as phone, patch('scene.path_grid',wraps=scene.path_grid) as grid:
                panels = scene.steps_3d(cr,320,160,cam,tr,t,scene.Room(),window)
                self.assertEqual([p.interval for p in panels],[(times[0],times[7]),(times[8],times[-1])])
                self.assertFalse(panels[0].contains(160,80))
                self.assertTrue(panels[1].contains(160,80))
                self.assertEqual(phone.call_count,visible)
                self.assertEqual([len(call.args[4])-1 for call in grid.call_args_list],[2,3])
        self.assertEqual((cam.yaw,cam.pitch,cam.zoom),(1.2,.7,1.4))

    def test_open_single_step_and_empty_window(self):
        tr = walking(gyro=None).finish()
        tr.walk = Walk(tr,lambda t:(0,30,-40) if t==tr.times[tr.steps[1]] else None)
        times = tr.walk.times
        cr = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32,320,260))
        def draw(window):
            return scene.steps_3d(cr,320,260,scene.Camera(),tr,times[1],scene.Room(),window)
        panels = draw((0.,tr.duration))
        self.assertEqual([p.interval for p in panels],[(times[0],times[0]),(times[1],times[1]),
                                                       (times[2],times[-1])])
        self.assertTrue(panels[-1].contains(300,230))
        self.assertEqual(draw((times[0]+.01,times[1]-.01)),[])
        self.assertEqual(draw(None)[0].interval,(times[1],times[1]))
        self.assertEqual(draw((times[1],times[1]))[0].rect,(0,0,320,260))

    def test_tilt_compensation_and_invalid_field(self):
        q = (cos(.4),sin(.4),0,0)
        local = rotate((q[0],-q[1],0,0),(0,20,-40))
        v,source = direction(q,True,local)
        self.assertEqual(source,'magnetic')
        self.assertAlmostEqual(v[1],1.)
        v,source = direction(q,False,(-28,0,0))
        self.assertAlmostEqual(v[0],1.)
        self.assertEqual(direction(q,True,(0,1000,0))[1],'relative')
        self.assertEqual(direction(q,False,None),(None,'unknown'))
        self.assertEqual(direction((cos(pi/4),sin(pi/4),0,0),True,local)[1],'unknown')

    def test_no_gyro_and_compass_loss(self):
        tr = walking(gyro=None).finish()
        walk = Walk(tr,lambda t:(0,30,-40) if 2<t<4 else None)
        self.assertEqual([leg.source for leg in walk.legs],['unknown','magnetic','unknown'])
        self.assertEqual(len(walk.times),8)
        self.assertEqual(walk.legs[0].points,[(0.,0.)])
        self.assertEqual(walk.legs[1].points[-1],(0.,4.))
        tr.walk = walk
        parts = scene.step_parts(walk,(0.,tr.duration))
        self.assertEqual(sum(b-a+1 for _,a,b in parts),8)
        cr = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32,320,160))
        with patch('scene.path_grid',wraps=scene.path_grid) as grid:
            scene.steps_3d(cr,320,160,scene.Camera(),tr,1.5,scene.Room(),(0.,tr.duration))
            self.assertEqual(grid.call_count,1)

    def test_render(self):
        for count,gyro,field in ((0,ZERO,None),(4,None,None),(4,None,(30,0,0)),(8,ZERO,None)):
            tr = walking(count,gyro=gyro).finish()
            tr.field_at = lambda t:field
            tr.walk = Walk(tr,tr.field_at)
            for w,h in ((320,220),(288,112),(720,230)):
                cr = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32,w,h))
                for t in (0.,2.,tr.duration):
                    camera = scene.Camera()
                    camera.yaw = 1.1
                    camera.pitch = .75
                    scene.steps_3d(cr,w,h,camera,tr,t,scene.Room())
                    scene.route(cr,w,h,tr,t,.7,1.,(0,0))


class Compass(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir='.')
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.folder = self.base/'compass'

    def test_iio(self):
        d = self.base/'iio:device0'
        d.mkdir()
        (d/'name').write_text('fleur-nanohub')
        self.assertIsNone(mag.device(self.base))
        (d/'in_magn_scale').write_text('0.00010000')
        for axis,value in zip('xyz',(1250,-2600,3150)):
            (d/f'in_magn_{axis}_raw').write_text(str(value))
        self.assertEqual(mag.device(self.base),d)
        self.assertEqual(mag.read_field(d),(12.5,-26.,31.5))
        (d/'in_magn_x_raw').write_text('')
        self.assertIsNone(mag.read_field(d))
        (d/'in_magn_y_raw').unlink()
        self.assertIsNone(mag.device(self.base))

    def test_hour_boundary_and_truncation(self):
        a,b = (0.,25.,-35.),(5.,20.,-35.)
        mag.append([(mag.HOUR-10**8,a),(mag.HOUR+10**8,b)],self.folder)
        p = self.folder/'1.mag'
        self.assertEqual(self.folder.stat().st_mode&0o777,0o700)
        self.assertEqual(p.stat().st_mode&0o777,0o600)
        with p.open('ab') as f:
            f.write(b'bad')
        fields = mag.Fields(3599,2,self.folder)
        self.assertIsNone(fields.at(.8))
        self.assertEqual(fields.at(1),a)
        self.assertEqual(fields.at(1.1),b)
        self.assertIsNone(fields.at(1.36))
        mag.append([(mag.HOUR+5*10**8,a)],self.folder)
        self.assertEqual(p.stat().st_size,2*mag.RECORD.size)
        self.assertEqual(mag.Fields(3600,1,self.folder).at(.5),a)

    def test_status_only(self):
        with patch('magnetometer.socket.socket') as sock:
            client = sock.return_value.__enter__.return_value
            for status in (b'on',b'imu',b'wait',b'off',b'error'):
                client.recv.return_value = status
                self.assertEqual(mag.recording(),status in (b'on',b'imu',b'wait'))
                client.sendall.assert_called_with(b'status')
            client.recv.side_effect = OSError
            self.assertFalse(mag.recording())

    def test_recorder_standby_and_stop(self):
        # Останавливаем бесконечный цикл после одного проверяемого перехода.
        for sensor,states,saved in ((None,[],0),('iio',[False],0),
                                    ('iio',[True,False],0),('iio',[True,True],1)):
            with patch.object(mag,'device',return_value=sensor), \
                 patch.object(mag,'recording',side_effect=states) as status, \
                 patch.object(mag,'collect',return_value=[(1,(1,2,3))]) as collect, \
                 patch.object(mag,'append') as save, \
                 patch.object(mag.time,'sleep',side_effect=StopIteration):
                with self.assertRaises(StopIteration):
                    mag.run()
                self.assertEqual(status.call_count,len(states))
                self.assertEqual(collect.call_count,int(len(states)>1))
                self.assertEqual(save.call_count,saved)

    def test_cache_and_late_compass_archive(self):
        log = runpy.run_path(storage.DECODER)
        ts = 10**12
        block = log['Block'](ts)
        block.wall = ts
        for i in range(250):
            a = round(1000*(G+2*sin(2*pi*i/25)))
            block.axes(ts+i*20_000_000,((0,0,a),(0,0,0)))
        path = self.base/'walk.flg.zst'
        path.write_bytes(block.encode())
        with patch.object(motion_cache,'ROOT',self.base/'cache'), \
             patch.object(storage,'Fields',lambda w,d:mag.Fields(w,d,self.folder)):
            old = storage.load(path,cached=True)
            self.assertEqual(len(old.steps),10)
            self.assertEqual(old.walk.legs[0].source,'relative')
            mag.append([(ts+i*40_000_000,(0,30,40)) for i in range(125)],self.folder)
            with patch('application.detect_steps',side_effect=AssertionError('Повторный расчёт')):
                fresh = storage.load(path,cached=True)
            self.assertEqual(old.steps,fresh.steps)
            self.assertEqual(fresh.walk.legs[0].source,'magnetic')
            motion_cache.clear()
            self.assertTrue(path.exists())
            self.assertEqual(mag.Fields(1000,1,self.folder).at(.25),(0,30,40))


if __name__=='__main__':
    unittest.main()
