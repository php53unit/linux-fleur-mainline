import io
from datetime import datetime, timedelta, timezone
from math import hypot, pi
from pathlib import Path
from types import SimpleNamespace
import runpy
import unittest
import tempfile
import motion_cache
from unittest.mock import patch

import cairo

import fusion
from application import Track
from domain import G, ZERO, attitude, corrected_motion, displacement, forces, level, rotate
from geomap import Map, project
from scene import Camera, Room, draw, trajectory, transfer_parts
from widgets import Timeline, time_window, timeline_bars
import storage

UP = (0., 0., G)


def samples(track, n, acc=UP, gyro=ZERO):
    for _ in range(n):
        stamp = len(track.times)*20_000_000
        track.append(stamp, stamp, acc, gyro)


class Physics(unittest.TestCase):
    def test_stationary_and_inverted(self):
        for a in [UP, (0, G, 0), (0, 0, -G), (G, 0, 0)]:
            tr = Track()
            samples(tr, 50, a)
            frame = tr.finish().frame(.52)
            gravity, contact, total = forces(frame.specific, 200)
            self.assertAlmostEqual(gravity[2], -G*.2)
            self.assertAlmostEqual(contact[2], G*.2)
            self.assertLess(hypot(*total), 1e-6)
            self.assertEqual(frame.position, ZERO)
        self.assertIsNone(level(ZERO))

    def test_turn(self):
        q = level(UP)
        for _ in range(50):
            q = attitude(q,.02,UP,(0,0,pi/2))
        x,y,z = rotate(q,(1,0,0))
        self.assertAlmostEqual(x,0,places=3)
        self.assertAlmostEqual(y,1,places=3)
        self.assertAlmostEqual(z,0,places=3)

    def test_forces(self):
        a = (2.,-3.,G+4)
        total = forces(a,250)[2]
        for value, expected in zip(total,(.5,-.75,1.)):
            self.assertAlmostEqual(value,expected)

    def test_rest_to_rest(self):
        tr = Track()
        samples(tr,30)
        samples(tr,25,(0,0,G+2))
        samples(tr,25,(0,0,G-2))
        samples(tr,30)
        tr.finish()
        self.assertAlmostEqual(tr.frame(1.90).position[2],.5,places=5)
        self.assertEqual(tr.frame(0).segment,tr.frame(1.8).segment)
        self.assertGreater(tr.frame(1.).position[2],.1)

    def test_constant_error(self):
        path = list(displacement([(i/50,(.1,.05,.13)) for i in range(100)]))
        self.assertLess(max(hypot(*p) for p in path),1e-9)

    def test_gap_or_long_motion_loses_position(self):
        tr = Track()
        samples(tr,20)
        samples(tr,240,UP,(0,0,.4))
        samples(tr,20)
        tr.append(8_000_000_000,8_000_000_000, UP,None)
        tr.append(8_020_000_000,8_020_000_000)
        tr.finish()
        self.assertIsNone(tr.frame(1.).position)
        self.assertNotEqual(tr.frame(0).segment,tr.frame(5.45).segment)
        self.assertIsNone(tr.frame(6.))
        self.assertFalse(tr.frame(8.).gyro)
        self.assertIsNone(tr.frame(8.02))

    def test_zero_as_first_frame(self):
        tr = Track()
        samples(tr,1,ZERO)
        samples(tr,1)
        tr.finish()
        self.assertIsNone(tr.frame(0))
        self.assertIsNotNone(tr.frame(.02))


class Trajectory(unittest.TestCase):
    def test_half_metre_and_stop(self):
        tr = Track()
        samples(tr,40)
        samples(tr,25,(2,0,G))
        samples(tr,25,(-2,0,G))
        samples(tr,400)
        tr.finish()
        self.assertEqual(len(tr.moves),1)
        first,last,correction = tr.moves[0]
        self.assertGreater(correction,0)
        self.assertFalse(tr.large_correction(tr.moves[0]))
        self.assertTrue(tr.large_correction((first,last,1.)))
        x,y,z = tr.position(last)
        self.assertAlmostEqual(x,.5,delta=.02)
        self.assertAlmostEqual(y,0)
        self.assertAlmostEqual(z,0,delta=.01)
        trail = tr.trails[1]
        self.assertEqual(trail.progress(tr,first),(0.,0.))
        self.assertGreater(trail.progress(tr,first+25)[1],.9)
        self.assertEqual(trail.progress(tr,last)[1],0)
        self.assertEqual(tr.position(last),tr.frame(tr.duration).position)
        self.assertEqual(trail.progress(tr,last),trail.progress(tr,len(tr.times)-1))

    def test_bias_changing_between_stops(self):
        data = [(i/100,(.12+.2*i/100,0.,0.)) for i in range(101)]
        path,correction = corrected_motion(data,(.2,0,0))
        self.assertLess(max(hypot(*p) for p in path),.00001)
        self.assertAlmostEqual(correction,.09333,places=4)
        self.assertGreater(hypot(*list(displacement(data))[-1]),.01)

    def test_rotation_and_short_noise(self):
        tr = Track()
        samples(tr,30)
        samples(tr,50,UP,(0,0,pi/2))
        samples(tr,30)
        samples(tr,2,(0.,0.,G+.6))
        samples(tr,30)
        tr.finish()
        self.assertFalse(tr.moves)
        self.assertEqual(tr.frame(tr.duration).position,ZERO)
        self.assertAlmostEqual(rotate(tr.frame(tr.duration).rotation,(1,0,0))[1],1.,places=4)

    def test_out_and_back(self):
        tr = Track()
        samples(tr,30)
        for sign in (1,-1):
            samples(tr,25,(0,0,G+sign*2))
            samples(tr,25,(0,0,G-sign*2))
            samples(tr,30)
        tr.finish()
        trail = tr.trails[1]
        self.assertEqual(len(trail.stops),2)
        self.assertEqual(len(tr.move_times),2)
        parts = transfer_parts(tr,(0.,tr.duration))
        self.assertEqual(len(parts),1)
        self.assertEqual(list(parts[0][1]),list(trail.indices))
        self.assertFalse(transfer_parts(tr,(1.8,2.0)))
        self.assertAlmostEqual(tr.frame(tr.duration).position[2],0.,places=5)
        self.assertAlmostEqual(trail.lengths[-1],1.,places=5)
        for w,h in ((320,112),(320,226),(768,280),(1024,480),(1440,660)):
            cr = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32,w,h))
            for t in (0,1.,1.9,2.5,tr.duration,tr.duration+1):
                trajectory(cr,w,h,Camera(),tr,t,tr.frame(t))

    def test_no_bridge_across_gap(self):
        tr = Track()
        for _ in range(2):
            samples(tr,30)
            samples(tr,25,(0,0,G+2))
            samples(tr,25,(0,0,G-2))
            samples(tr,30)
            samples(tr,1,None,None)
        tr.finish()
        self.assertEqual(len(tr.trails),2)
        for segment in (1,2):
            trail = tr.trails[segment]
            self.assertEqual(tr.position(trail.indices[0]),ZERO)
            self.assertAlmostEqual(trail.lengths[-1],.5,places=5)
        self.assertIsNone(tr.frame(tr.duration))
        window = (1.,tr.move_times[1]+.32)
        parts = transfer_parts(tr,window)
        self.assertEqual(len(parts),2)
        self.assertTrue(all(window[0]<=tr.times[i]<=window[1] for _,ids in parts for i in ids))
        self.assertNotIn(tr.trails[2].stops[0],parts[1][1])
        cr = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32,320,160))
        for t,visible in ((0.,0),(1.2,1),(tr.duration,0)):
            with patch('scene.phone') as phone:
                panels = trajectory(cr,320,160,Camera(),tr,t,tr.frame(t),window)
                self.assertEqual([p.interval for p in panels],
                                 [(tr.times[a],tr.times[b]) for a,b,_ in tr.moves])
                self.assertEqual(phone.call_count,visible)

    def test_round_trip_without_intermediate_stop(self):
        tr = Track()
        samples(tr,30)
        samples(tr,25,(0,0,G+2))
        samples(tr,50,(0,0,G-2))
        samples(tr,25,(0,0,G+2))
        samples(tr,30)
        tr.finish()
        self.assertEqual(len(tr.moves),1)
        self.assertAlmostEqual(tr.trails[1].lengths[-1],1.,delta=.001)
        self.assertAlmostEqual(hypot(*tr.frame(tr.duration).position),0.,places=5)

    def test_unfinished_motion_and_missing_gyro(self):
        tr = Track()
        samples(tr,30)
        samples(tr,20,(0,0,G+1))
        samples(tr,1,UP,None)
        samples(tr,30)
        samples(tr,50,(0,0,G-1))
        tr.finish()
        self.assertFalse(tr.moves)
        self.assertIsNone(tr.frame(.8).position)
        self.assertIsNone(tr.frame(tr.duration).position)


class Archives(unittest.TestCase):
    def test_rmc_utc_and_speed(self):
        ns = int(datetime(2026,12,28,tzinfo=timezone.utc).timestamp())*10**9
        line = '$GNRMC,235959.500,A,4930.000,S,01315.000,W,71.139,0,271226'
        delta,speed = storage.rmc_data(line,ns)
        self.assertEqual(delta,-.5)
        self.assertAlmostEqual(speed*3.6,131.749428)
        for bad in (line.replace('271226','321226'),line.replace('71.139','nan'),'$GNRMC,'):
            self.assertEqual(storage.rmc_data(bad,ns),(None,None))

    def test_nmea(self):
        a = storage.point('$GNGGA,0,4930.000,S,01315.000,W,1,08,1,0')
        b = storage.point('$GPRMC,0,A,4930.000,S,01315.000,W,1,0,0')
        self.assertEqual(a,b)
        self.assertEqual(a,(-49.5,-13.25))
        with self.assertRaises(ValueError):
            storage.point('$GNGGA,0,9160.000,N,01315.000,E,1,08,1,0')

    def test_gps_lost_and_recovered(self):
        tr = Track()
        tr.append(0,0,gps=True)
        for t,p in [(1,(2,3)),(2,None),(5,(2,4)),(9,(2,5))]:
            tr.append(t*10**9,t*10**9,gps=True,point=p)
        tr.finish()
        self.assertIsNone(tr.fix(.99))
        self.assertEqual(tr.fix(1.),(2,3))
        self.assertIsNone(tr.fix(2.))
        self.assertIsNone(tr.fix(8.))
        self.assertEqual(tr.fix(9.),(2,5))
        self.assertEqual([row[-1] for row in Map(tr,None).points],[True,True,True])

    def test_flg1_repeated_and_incomplete(self):
        log = runpy.run_path(storage.DECODER)
        block = log['Block'](0)
        pair = ((1,2,9807),(1000,2000,3000))
        for t in (0,20_000_000):
            block.axes(t,pair)
            block.gps(t,b'$GNGGA,0,4930.000,S,01315.000,W,1,08,1,0*00')
        raw = block.encode()
        # Проверяем штатный декодер и zstd, без записи файлов с геоданными.
        unpacked = storage.subprocess.check_output(['/usr/bin/zstd','-dcq'],input=raw)
        with patch('storage.subprocess.Popen') as process:
            proc = process.return_value.__enter__.return_value
            proc.wait.return_value = 0
            proc.stdout = io.BytesIO(unpacked+unpacked[:12])
            tr = storage.load(Path('test.flg.zst'))
        self.assertTrue(tr.warning)
        self.assertEqual(len(tr.times),2)
        self.assertEqual(tr.fix(.02),(-49.5,-13.25))
        self.assertAlmostEqual(tr.frame(0).specific[2],9.807,places=5)

    def test_day_boundaries_and_boot_change(self):
        midnight = datetime(2026,12,28)
        ns = int(midnight.timestamp()) * 10**9
        prev, current = Path('prev'), Path('current')
        def reading(utc, boot):
            return (utc,boot,'I',0,0,9807,0,0,0,'','')
        logs = {prev: [reading(ns-20_000_000,100),reading(ns,200)],
                current: [reading(ns+10**9,1),reading(ns+86_400*10**9,2)]}
        def unpack(path):
            obj = unittest.mock.MagicMock()
            obj.__enter__.return_value.stdout = path
            obj.__enter__.return_value.wait.return_value = 0
            return obj
        with patch('storage.unpack',unpack), patch('storage.decoder',return_value=logs.get):
            today = storage.Day(midnight.date(),(prev,current))
            tr = storage.load(today)
            before = storage.load(storage.Day(today.date-timedelta(days=1),(prev,)))
            self.assertEqual(list(tr.times), [0.,1.])
            self.assertEqual(len(before.times),1)
            self.assertIsNone(tr.frame(.5))
            self.assertFalse(tr.warning)
            self.assertIsNone(storage.load(today,lambda:True))

    def test_catalog_hour_files(self):
        first = Path('20261228T11Z-first.flg.zst')
        second = Path('20261228T12Z-second.flg.zst')
        with patch('storage.archives',return_value=[(second,'вторая'),(first,'первая')]), \
             patch.object(Path,'stat',return_value=unittest.mock.Mock(st_mtime_ns=1)):
            choices = storage.catalog()
        day, label = choices[0]
        self.assertEqual(day.paths,(first,second))
        self.assertIn('28.12.2026',label)
        self.assertEqual([item[0] for item in choices[1:]], [second, first])

    def test_jumps(self):
        tr = Track()
        for t,p in [(0,(0,0)),(1,(0,.0002)),(2,(0,.02)),(3,None),(50,(0,4.4))]:
            tr.append(t*10**9,t*10**9,gps=True,point=p)
        tr.finish()
        self.assertEqual(tr.jump_times,[2.,50.])
        self.assertEqual(tr.fix(2.),(0,.02))
        self.assertGreater(tr.jumps[50.],480000)
        m = Map(tr,None)
        self.assertEqual([row[3] for row in m.points],[True,False,True,True])
        self.assertEqual(len(m.jumps),2)
        self.assertEqual(len(m.route(256)),3)

    def test_projection_and_render(self):
        self.assertEqual(project(0,0),(.5,.5))
        tr = Track()
        samples(tr,20)
        for t,lon in [(0,179.99999),(.2,-179.99999)]:
            tr.append(int(t*1e9),int(t*1e9),gps=True,point=(10,lon))
        tr.finish()
        m = Map(tr,None)
        for w,h in ((320,220),(768,160),(1024,490),(1440,610)):
            cr = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32,w,h))
            m.fit(w,h)
            self.assertGreater(m.zoom,12)
            m.draw(cr,w,h,.21)
            draw(cr,w,h,Room(),Camera(),tr,.21,tr.frame(.21))


class TimeScale(unittest.TestCase):
    def test_zoom_at_moving_midpoint(self):
        # Пальцы раздвинулись втрое и сдвинулись вправо.
        left,span = time_window(600,600/3,180,.6)
        self.assertEqual((left,span),(60,200))
        self.assertEqual(left+.6*span,180)
        self.assertEqual(time_window(600,span,left+90,0),(150,200))
        self.assertEqual(time_window(600,span*4,180,.6),(0,600))

    def test_edges_and_short_tracks(self):
        self.assertEqual(time_window(120,10,2,.8),(0,10))
        self.assertEqual(time_window(120,10,119,.1),(110,10))
        self.assertEqual(time_window(120,.05,15,.5),(14.5,1))
        self.assertEqual(time_window(.3,.05,.1,.5),(0,.3))

    def test_bars_include_end_and_skip_gaps(self):
        tr = Track()
        for second in (0,2,5,7):
            stamp = second*10**9
            tr.append(stamp,stamp,UP,ZERO)
        tr.finish()
        self.assertEqual(timeline_bars(tr,2,3,3),[3,0,3])
        self.assertEqual(timeline_bars(tr,2.1,2.8,3),[0,0,0])
        self.assertEqual(timeline_bars(tr,6,1,4),[0,0,0,3])
        self.assertEqual(timeline_bars(tr,5,0,3,series=True),[3,0,0])

    def test_overview_uses_only_visible_seconds(self):
        tr = SimpleNamespace(seconds=[9,9,0,0,-1,-1,0,0,0,9])
        self.assertEqual(timeline_bars(tr,2,6,3),[3,0,3])

    def test_series_excludes_neighbours_in_same_second(self):
        tr = SimpleNamespace(seconds=[9,0,0,0,0,0,9],
                             times=[.1,.5,2.,4.,6.5,6.7],peaks=[9,0,0,0,0,9])
        self.assertEqual(timeline_bars(tr,.5,6,3,series=True),[3,3,3])

    def test_zoom_and_pan_inside_series(self):
        starts = []
        bar = SimpleNamespace(start=13.14,end=19.64,bounds=SimpleNamespace(set_visible=starts.append),
                              first=SimpleNamespace(set_text=lambda _:None),last=SimpleNamespace(set_text=lambda _:None),
                              graph=SimpleNamespace(queue_draw=lambda:None),on_window=None)
        Timeline.show_span(bar,2.,0.,.5)
        self.assertEqual((bar.left,bar.span),(bar.start,2.))
        Timeline.show_span(bar,2.,35.,.5)
        self.assertEqual(bar.left+bar.span,bar.end)
        Timeline.show_span(bar,500.,0.,.5)
        self.assertEqual((bar.left,bar.span),(bar.start,bar.end-bar.start))
        self.assertEqual(starts,[True,True,False])

    def test_map_clipping_and_marker_positions(self):
        tr = SimpleNamespace(jump_times=[2,12,27],walk=SimpleNamespace(starts=[14,24]))
        view = SimpleNamespace(track=tr,mode='map',width=lambda:100,
                               left=10,span=10,bars=[0]*33,path_starts=[19],
                               map_ranges=[(0,4),(8,11),(18,21),(22,25)],
                               slider=SimpleNamespace(get_value=lambda:15,has_visible_focus=lambda:False))
        def draw_scale():
            surface = cairo.ImageSurface(cairo.FORMAT_ARGB32,116,40)
            Timeline.draw(view,None,cairo.Context(surface))
            data = surface.get_data()
            return lambda x,y: any(data[(116*y+x)*4:(116*y+x+1)*4])
        pixel = draw_scale()
        self.assertTrue(pixel(12,38) and pixel(96,38))
        self.assertFalse(pixel(36,38))
        self.assertTrue(pixel(28,3) and pixel(58,20))
        view.mode = 'walk'
        pixel = draw_scale()
        self.assertTrue(pixel(48,3))
        self.assertFalse(pixel(28,3) or pixel(12,38))
        view.mode = 'continuous'
        self.assertTrue(draw_scale()(98,3))


class MapViewport(unittest.TestCase):
    def view(self,offsets):
        # Смещения в пикселях от Гринвича на экваторе при масштабе 19.
        tr = Track()
        for i,x in enumerate(offsets):
            stamp = i*2*10**9
            point = None if x is None else (0.,x*360/2**27)
            tr.append(stamp,stamp,gps=True,point=point)
        m = Map(tr.finish(),None)
        m.x = m.y = .5
        m.zoom = 19
        return m

    def test_time_edges_between_fixes_and_reset(self):
        m = self.view([-80,80,120])
        original = m.route(2**27)
        m.set_window((.5,1.5))
        part = m.route(2**27)
        self.assertEqual([p[0] for p in part],[.5,1.5])
        self.assertEqual([(p[1]-.5)*2**27 for p in part],[-40.,40.])
        self.assertIsNone(m.marker(.49))
        self.assertIsNotNone(m.marker(.5))
        self.assertIsNotNone(m.marker(1.5))
        self.assertIsNone(m.marker(1.51))
        m.set_window((2.,4.))
        self.assertEqual(m.gps,m.points[1:])
        self.assertEqual((m.x,m.y,m.zoom),(.5,.5,19))
        m.fit(320,220)
        self.assertAlmostEqual((m.x-.5)*2**27,100.)
        m.set_window(None)
        self.assertEqual(m.route(2**27),original)
        self.assertEqual(m.gps,m.points)

    def test_no_bridge_over_missing_fixes_or_jump(self):
        m = self.view([-1000,1000,None,0,5])
        self.assertEqual([p[0] for p in m.pins],[2.])
        for span in ((.1,1.9),(2.1,5.9)):
            m.set_window(span)
            self.assertFalse(m.gps or m.pins)
            self.assertIsNone(m.marker(span[0]))
            m.fit(320,220)
            self.assertEqual((m.x,m.y,m.zoom),(.5,.5,19))
        m.set_window((2.,6.))
        self.assertEqual(m.pins,m.jumps)
        self.assertEqual([p[0] for p in m.gps],[2.,6.])
        self.assertTrue(m.gps[-1][3])
        m.set_window((6.,7.))
        self.assertFalse(m.pins)
        m.set_window(None)
        self.assertTrue(m.pins)

    def test_draw_only_selected_part(self):
        m = self.view([-120,0,120])
        m.set_window((1.,3.))
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32,320,200)
        m.draw(cairo.Context(surface),320,200,4.)
        data = surface.get_data()
        def rgb(x):
            i = (100*320+x)*4
            return bytes(data[i:i+3])[::-1].hex()
        self.assertEqual(rgb(130),'00bc94')
        self.assertEqual(rgb(190),'00bc94')
        for x in (40,70,250,280):
            self.assertIn(rgb(x),('111d28','284252'))

    def test_pinch_moves_with_fingers_without_accumulating(self):
        m = self.view([0])
        anchor = m.world_at(40,-20)
        for factor in (1.25,1.75,.6,32,1.):
            m.pinch(19,anchor,factor,-12,38)
            self.assertAlmostEqual(2**(m.zoom-19),min(8,factor))
            for actual,wanted in zip(m.world_at(-12,38),anchor):
                self.assertAlmostEqual(actual,wanted,places=14)
        for bad in (0,-1,float('nan')):
            m.pinch(19,anchor,bad,0,0)
            self.assertEqual(m.zoom,19)

    def test_crossing_reentry_gap_and_pan(self):
        m = self.view([-100,100,-100,None,0,0])
        spans = m.visible_times(100,120)
        self.assertEqual(spans,[(.5,1.5),(2.5,3.5),(8.,10.)])
        self.assertIs(m.visible_times(100,120),spans)
        m.pinch(19,(.5,.5),2,0,0)
        self.assertEqual(m.visible_times(100,120),[(.75,1.25),(2.75,3.25),(8.,10.)])
        self.assertEqual(m.visible_times(400,120),[(0.,4.),(8.,10.)])
        m.x += .01
        self.assertEqual(m.visible_times(400,120),[])

    def test_jump_singletons_and_scale_strip(self):
        m = self.view([-1000,1000,None,0])
        self.assertEqual(m.visible_times(100,120),[(6.,6.)])
        m.y -= 40/2**27
        self.assertEqual(m.visible_times(100,120),[])
        self.assertEqual(m.visible_times(100,160),[(6.,6.)])
        self.assertEqual(self.view([None]).visible_times(100,160),[])

    def test_crossing_at_block_boundary(self):
        m = self.view([-100]*128+[100]*128)
        self.assertEqual(m.visible_times(100,120),[(254.5,255.5)])
        self.assertEqual(m.visible_times(300,120),[(0.,510.)])

    def test_fractional_tiles_without_network_or_seams(self):
        m = self.view([0])
        m.working = True
        tile = cairo.ImageSurface(cairo.FORMAT_RGB24,256,256)
        cr = cairo.Context(tile)
        cr.set_source_rgb(1,1,1)
        cr.paint()
        for zoom in (17.4,19.75,22):
            m.zoom = zoom
            size = 256*2**zoom
            surface = cairo.ImageSurface(cairo.FORMAT_ARGB32,320,180)
            args = cairo.Context(surface),320,180,size/2-160.4,size/2-90.2
            m.background(*args)
            self.assertEqual(len(m.visible),4)
            self.assertEqual({key[0] for key in m.visible},{min(19,int(zoom))})
            m.images = dict.fromkeys(m.visible,tile)
            m.background(*args)
            self.assertEqual(set(surface.get_data()),{255})


class Cache(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir='.')
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.root = self.base/'tracks'
        override = patch.object(motion_cache,'ROOT',self.root)
        override.start()
        self.addCleanup(override.stop)
        self.log = runpy.run_path(storage.DECODER)

    def make(self, name, start):
        path = self.base / (name+'.flg.zst')
        block = self.log['Block'](start)
        block.wall = start
        pair = ((10,20,9807),(0,0,0))
        for i in range(50):
            block.axes(start+i*20_000_000,pair)
        block.gps(start,b'$GNGGA,0,4930.000,S,01315.000,W,1,08,1,0*00')
        path.write_bytes(block.encode())
        return path

    def test_cached_day_and_changes(self):
        noon = datetime(2026,12,28,12)
        ns = int(noon.timestamp()*1e9)
        a = self.make('a',ns)
        b = self.make('b',ns+3*10**9)
        day = storage.Day(noon.date(),(a,b))
        raw = storage.load(day,cached=True)
        self.assertEqual(list(raw.seconds)[1:3],[-1,-1])
        self.assertEqual(self.root.stat().st_mode & 0o777,0o700)
        self.assertEqual(len(list(self.root.glob('frames-*.zip'))),2)
        self.assertEqual(len(list(self.root.glob('summary-*.zip'))),1)
        with patch('storage.unpack',side_effect=AssertionError('Повторное чтение')):
            warm = storage.load(day,cached=True)
        self.assertEqual(raw.events,warm.events)
        self.assertEqual(raw.frame(3.1),warm.frame(3.1))
        self.assertEqual(raw.seconds,warm.seconds)
        self.assertEqual(raw.positions.tobytes(),warm.positions.tobytes())
        self.make('b',ns+4*10**9)
        with patch('storage.unpack',wraps=storage.unpack) as read:
            changed = storage.load(day,cached=True)
        self.assertEqual(read.call_count,1)
        self.assertEqual(read.call_args.args[0],b)
        self.assertAlmostEqual(changed.duration,4.98)

    def test_spoof_detection_from_archive_and_both_caches(self):
        noon = datetime(2026,12,28,12)
        ns = int(noon.timestamp())*10**9
        path = self.base/'spoof.flg.zst'
        block = self.log['Block'](0)
        block.wall = ns
        for i in range(5):
            t = i*10**9
            block.gps(t,b'$GNGGA,000000,4930.000,S,01315.000,W,1,08,1,0*00')
            block.gps(t+100000000,b'$GNRMC,000000,A,4930.000,S,01315.000,W,1,0,130425*00')
        path.write_bytes(block.encode())
        for source in (path,storage.Day(noon.date(),(path,))):
            raw = storage.load(source,cached=True)
            with patch('storage.unpack',side_effect=AssertionError('Повторное чтение')):
                warm = storage.load(source,cached=True)
            self.assertEqual(len(warm.rmc),5)
            self.assertEqual(raw.rmc,warm.rmc)
            for track in (raw,warm):
                self.assertFalse(fusion.good_fixes(track))
                self.assertEqual(track.fix(3.2),(-49.5,-13.25))
                self.assertTrue(fusion.Continuous(.7).build(track).gps_blocked(1.))

    def test_previous_fix_same_day_only(self):
        noon = datetime(2026,12,28,12)
        source = self.base/'new.flg.zst'
        yesterday = self.base/'old.flg.zst'
        prior = self.base/'prior.flg.zst'
        future = self.base/'future.flg.zst'
        def archive(path,when):
            block = self.log['Block'](0)
            block.wall = int(when.timestamp())*10**9
            for i in range(4):
                block.gps(i*10**9,b'$GNGGA,0,4930.000,S,01315.000,W,1,08,1,0*00')
            path.write_bytes(block.encode())
        archive(yesterday,noon-timedelta(days=1))
        archive(prior,noon-timedelta(minutes=2))
        archive(future,noon+timedelta(minutes=1))
        day = storage.Day(noon.date(),(yesterday,prior,source,future))
        with patch.object(storage,'LOGS',self.base),patch('storage.catalog',return_value=[(day,'')]):
            self.assertEqual(storage.previous_fix(source,noon.timestamp(),.7),(-117.,(-49.5,-13.25)))
            self.assertIsNone(storage.previous_fix(prior,(noon-timedelta(minutes=2)).timestamp(),.7))
            self.assertIsNone(storage.previous_fix(source,noon.timestamp(),.7,lambda:True))

    def test_move_summary(self):
        tr = Track()
        samples(tr,30)
        samples(tr,25,(0,0,G+2))
        samples(tr,25,(0,0,G-2))
        samples(tr,30)
        tr.finish()
        path = self.root/'summary-test.zip'
        motion_cache.save_summary(path,tr,17,lambda:False)
        saved = motion_cache.summary(path,tr,17)
        self.assertIsNotNone(saved)
        self.assertEqual(saved[-1],tr.moves)
        other = Track()
        other.times,other.flags,other.duration = tr.times,tr.flags,tr.duration
        other.finish(summary=saved)
        self.assertEqual(other.trails[1].lengths,tr.trails[1].lengths)
        self.assertEqual(other.move_times,tr.move_times)
        tr.moves = [(0,len(tr.times),0.)]
        motion_cache.save_summary(path,tr,17,lambda:False)
        self.assertIsNone(motion_cache.summary(path,tr,17))

    def test_bad_cache_clear_and_no_access(self):
        p = self.make('archive',10**12)
        before = p.read_bytes()
        raw = storage.load(p,cached=True)
        for f in self.root.glob('*.zip'):
            self.assertEqual(f.stat().st_mode & 0o777,0o600)
            f.write_bytes(b'broken zip')
        self.assertEqual(storage.load(p,cached=True).events,raw.events)
        other = self.root/'unrelated'
        other.write_bytes(b'test')
        motion_cache.clear()
        self.assertEqual(list(self.root.iterdir()),[other])
        self.assertEqual(p.read_bytes(),before)
        with patch.object(motion_cache,'ROOT',other):
            self.assertEqual(storage.load(p,cached=True).events,raw.events)

    def test_exact_midnight(self):
        midnight = datetime(2026,12,28)
        ns = int(midnight.timestamp()*1e9)
        a = self.make('boundary',ns-500_000_000)
        days = [src for src,_ in storage.catalog(self.base) if isinstance(src,storage.Day)]
        self.assertEqual(len(days),2)
        self.assertEqual([len(storage.load(day,cached=True).times) for day in days],[25,25])
        self.assertEqual(len(storage.load(a,cached=True).times),50)


if __name__=='__main__':
    unittest.main()
