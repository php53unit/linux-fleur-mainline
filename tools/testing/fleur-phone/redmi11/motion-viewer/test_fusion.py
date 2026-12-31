"""Проверки непрерывного пути на известных движениях."""
from math import cos, hypot, pi, sin
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

import cairo
import fusion
import magnetometer
import scene
from domain import G, ZERO, distance, rotate
from geomap import Map
from test_motion import Track, samples
from test_walking import walking

NORTH = (0.,25.,-40.)


def build(track,field=lambda t:None,stride=.70,profile=None):
    track.finish()
    track.field_at = field
    return fusion.Continuous(stride,profile).build(track)


def fixes(tr,speed,spike=False):
    for i in range(30):
        point = (i*speed/111195,0.)
        if spike and i==12:
            point = (21.,1.)
        tr.append(i*10**9,i*10**9,gps=True,point=point)


class StepMap(unittest.TestCase):
    def route(self,field=lambda _:NORTH,loss=True):
        tr = walking(28)
        for i in range(4):
            t = i*10**9
            tr.append(t,t,gps=True,point=(54.,179.99999))
        if loss:
            tr.append(4*10**9,4*10**9,gps=True)
        for i in range(9,16):
            t = i*10**9
            tr.append(t,t,gps=True,point=(54.,-179.99995))
        tr.finish()
        tr.field_at = field
        return tr

    def test_loss_turn_resume_and_rewind(self):
        tr = self.route(lambda t:NORTH if t<7 else (-25.,0.,-40.))
        # Телефон поворачивается вправо вместе с пешеходом. В мировой
        # системе магнитный север при этом остаётся на месте.
        for i,t in enumerate(tr.times):
            if t>=7:
                tr.values[7*i],tr.values[7*i+3] = cos(pi/4),-sin(pi/4)
        path = fusion.MapPath(tr,.7,None)
        leg = path.at(5.)
        self.assertEqual((leg.anchor,leg.start,leg.end),(3.,4.,11.))
        self.assertIsNone(path.at(3.9))
        self.assertIsNone(path.at(11.))
        self.assertEqual(leg.count(10.),14)
        self.assertAlmostEqual(leg.offsets[-1][0],5.6)
        self.assertAlmostEqual(leg.offsets[-1][1],5.6)
        m = Map(tr,None,path)
        self.assertTrue(m.points[m.times.index(11.)][3])
        self.assertEqual(m.position(11.),(54.,-179.99995))
        self.assertLess(m.position(10.)[1],-179.)
        self.assertAlmostEqual(distance(m.position(3.),m.position(6.)),4.2,delta=.02)
        self.assertAlmostEqual(distance(m.position(3.),m.position(4.)),1.4,delta=.02)
        self.assertIsNone(tr.fix(6.))
        slow = fusion.MapPath(tr,.5,None)
        self.assertAlmostEqual(slow.at(10.).offsets[-1][0],4.)
        for w,h in ((320,220),(768,184),(1024,270),(1440,400)):
            cr = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32,w,h))
            m.fit(w,h,leg)
            for t in (0.,3.,4.,7.,10.,12.,6.):
                m.draw(cr,w,h,t)

    def test_silence_unknown_heading_and_absent_anchor(self):
        tr = self.route(lambda _:None,False)
        path = fusion.MapPath(tr,.7,None)
        leg = path.at(6.)
        self.assertEqual(leg.start,5.5)
        self.assertFalse(leg.times)
        self.assertEqual(leg.count(6.),0)
        self.assertEqual(Map(tr,None,path).position(6.),tr.fix(3.))
        tr.events = []
        tr.finish()
        empty = fusion.MapPath(tr,.7,None)
        self.assertFalse(empty.fixes)
        self.assertIsNone(Map(tr,None,empty).position(6.))

    def test_spoof_prior_anchor_and_profile(self):
        tr = walking(12)
        for i in range(8):
            t = i*10**9
            tr.append(t,t,gps=True,point=(34.,8.),rmc=(-86400.,0.))
        tr.finish()
        tr.field_at = lambda t:(200.,180.,-40.)
        profile = ((200.,30.,160.),250.)
        path = fusion.MapPath(tr,.7,profile,lambda:(-400.,(52.,20.)))
        m = Map(tr,None,path)
        self.assertTrue(path.blocked(3.))
        self.assertEqual(path.at(3.).gap,0.)
        self.assertEqual(m.times,[-400.])
        m.fit(320,220)
        times = path.at(3.).times
        self.assertEqual(m.visible_times(320,220),[(times[0],times[-1])])
        self.assertEqual(Map(tr,None).position(3.),(34.,8.))
        self.assertAlmostEqual(distance((52.,20.),m.position(7.)),8.4,delta=.02)
        self.assertEqual(path.at(7.).count(7.),12)
        m.set_window((0.,times[0]-.1))
        self.assertFalse(m.gps or m.trails)
        self.assertIsNone(m.marker(.1))
        m.set_window((times[0],times[2]))
        self.assertFalse(m.gps)
        self.assertEqual([pt[0] for pt in m.trails[path.at(3.)]],times[:3])
        self.assertFalse(fusion.MapPath(tr,.7,profile,lambda:(20.,(52.,20.))).fixes)

    def test_visible_steps_do_not_fill_pauses(self):
        tr = self.route()
        tr.steps = type(tr.steps)('I',[i for i in tr.steps if not 6<tr.times[i]<8])
        path = fusion.MapPath(tr,.7,None)
        m = Map(tr,None,path)
        m.fit(320,220)
        steps = path.at(5.).times
        self.assertEqual(m.visible_times(320,220),
                         [(m.times[0],max(t for t in steps if t<=6)),
                          (min(t for t in steps if t>=8),steps[-1]),(11.,15.)])
        m.set_window((6.,8.))
        self.assertFalse(m.gps or m.trails)
        self.assertIsNone(m.marker(7.))

    def test_step_window_fit_and_markers(self):
        tr = self.route()
        path = fusion.MapPath(tr,.7,None)
        leg = path.at(5.)
        m = Map(tr,None,path)
        m.set_window((5.,6.))
        self.assertFalse(m.gps)
        part = m.trails[leg]
        self.assertEqual([p[0] for p in part],[5.,5.14,5.64,6.])
        m.fit(320,220)
        self.assertAlmostEqual(m.y,(part[0][2]+part[-1][2])/2,places=13)
        self.assertIsNone(m.marker(4.9))
        self.assertEqual(m.marker(5.2)[0],part[1])
        self.assertIsNone(m.marker(6.1))
        self.assertEqual(m.position(11.),tr.fix(11.))
        m.set_window((11.,13.))
        self.assertFalse(m.trails)
        self.assertEqual([p[0] for p in m.gps],[11.,12.,13.])
        m.set_window(None)
        self.assertEqual(m.trails,m.walks)


class Combined(unittest.TestCase):
    def test_long_walk_keeps_stride_and_height(self):
        tr = walking(40)
        samples(tr,50)
        f = build(tr)
        self.assertEqual(len(f.sections),1)
        self.assertEqual(len(f.starts),1)
        self.assertEqual(len(tr.steps),40)
        section = f.sections[0]
        self.assertEqual([section.times[i] for i in section.steps],[tr.times[i] for i in tr.steps])
        self.assertIsNone(tr.frame(9.).position)
        state = f.at(9.)[1]
        self.assertGreater(state.point[1],10.)
        self.assertTrue(state.flags & fusion.WEAK)
        self.assertGreater(max(f.sections[0].points[2::3]),.004)
        end = f.at(tr.duration)[1]
        self.assertAlmostEqual(end.point[1],28.)
        self.assertAlmostEqual(end.point[2],0.)
        self.assertEqual(end.speed,0.)
        self.assertAlmostEqual(fusion.Continuous(.8).build(tr).at(tr.duration)[1].point[1],32.)

    def test_walk_overlapping_hand_displacement(self):
        tr = walking(6)
        samples(tr,30)
        f = build(tr)
        # Даже если инерциальная оценка имеется, не суммируем её со шагами.
        self.assertTrue(tr.moves)
        self.assertAlmostEqual(f.at(tr.duration)[1].point[1],4.2)
        self.assertAlmostEqual(f.at(tr.duration)[1].point[2],0.)
        self.assertEqual(len(f.starts),1)

    def test_walk_then_lift(self):
        tr = walking(32)
        samples(tr,42)
        samples(tr,25,(0,0,G+3))
        samples(tr,25,(0,0,G-3))
        samples(tr,100)
        f = build(tr,lambda _:NORTH)
        end = f.at(tr.duration)[1]
        self.assertAlmostEqual(end.point[1],22.4)
        self.assertAlmostEqual(end.point[2],.75,places=4)
        self.assertEqual(end.speed,0.)
        self.assertEqual(len(f.starts),2)
        self.assertEqual(len(f.sections[0].steps),32)
        for w,h in ((306,112),(320,226),(768,250),(1024,530),(1440,620)):
            cr = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32,w,h))
            for t in (0.,1.5,7.,17.,18.5,tr.duration,tr.duration+1):
                scene.continuous(cr,w,h,scene.Camera(),tr,t,f,'')

    def test_six_seconds_without_steps(self):
        tr = Track()
        samples(tr,30)
        for count,acc in ((25,1.),(250,0.),(25,-1.)):
            samples(tr,count,(0,0,G+acc),(0,0,.08))
        samples(tr,30)
        f = build(tr)
        self.assertFalse(tr.moves)
        self.assertFalse(tr.steps)
        self.assertEqual(f.at(5.)[1].flags & fusion.SOURCE,fusion.INERTIAL)
        self.assertAlmostEqual(f.at(tr.duration)[1].point[2],2.75,places=4)

    def test_no_position_drift_when_still_or_turning(self):
        tr = Track()
        samples(tr,100)
        samples(tr,50,gyro=(0,0,pi/2))
        samples(tr,400)
        fixes(tr,1.)
        f = build(tr,lambda _:NORTH)
        self.assertFalse(f.starts)
        self.assertEqual(f.at(9.)[1].point,ZERO)
        self.assertEqual(f.gps_updates,0)
        self.assertIsNone(f.at(tr.duration)[1])

    def test_gap_and_cancel(self):
        tr = walking(12)
        samples(tr,40)
        samples(tr,1,None,None)
        samples(tr,30)
        f = build(tr)
        self.assertEqual(len(f.sections),2)
        self.assertIsNone(f.at(tr.times[-31])[1])
        self.assertEqual(f.at(tr.duration)[1].point,ZERO)
        self.assertIsNone(fusion.Continuous(.7).build(tr,lambda: True))
        first,last = f.sections
        gap = tr.times[-31]
        self.assertEqual(scene.continuous_parts(f,0.,(gap,gap+.01)),[])
        self.assertEqual(scene.continuous_parts(f,0.,(4.,tr.duration)),
                         [(first,4.,first.times[-1]),(last,last.times[0],tr.duration)])
        cr = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32,320,180))
        panels = scene.continuous(cr,320,180,scene.Camera(),tr,0.,f,'',(4.,tr.duration-.1))
        self.assertEqual([p.interval for p in panels],[(part.times[0],part.times[-1]) for part in f.sections])
        self.assertEqual(scene.continuous(cr,320,180,scene.Camera(),tr,0.,f,'',(gap,gap+.01)),[])

    def test_continuous_window_edges_markers_and_phone(self):
        tr = walking(24)
        path = build(tr)
        part = path.sections[0]
        a,b = part.times[part.steps[4]]+.01,part.times[part.steps[9]]-.01
        cr = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32,320,180))
        for t,visible in ((0.,0),(a,1),(b,1),(tr.duration,0)):
            with patch('scene.phone') as phone, patch('scene.path_grid',wraps=scene.path_grid) as grid, \
                 patch('scene.dot',wraps=scene.dot) as dot:
                scene.continuous(cr,320,180,scene.Camera(),tr,t,path,'',(a,b))
                self.assertEqual(phone.call_count,visible)
                points = grid.call_args.args[4]
                self.assertEqual((points[0],points[-1]),(part.at(a).point,part.at(b).point))
                self.assertEqual(sum(c.args[2]==2.3 for c in dot.call_args_list),4)

    def test_long_unconstrained_motion(self):
        tr = Track()
        samples(tr,25)
        samples(tr,1200,gyro=(0,0,.4))
        samples(tr,25)
        f = build(tr)
        self.assertEqual(f.at(15)[1].flags,fusion.HOLD)
        self.assertEqual(f.at(15)[1].length,0.)

    def test_magnetic_direction_and_rejection(self):
        tr = walking(20)
        samples(tr,40)
        f = build(tr,lambda t:(-25.,0.,-40.) if t<5 else (500.,0.,0.))
        self.assertGreater(f.mag_updates,0)
        self.assertGreater(f.rejected,0)
        self.assertAlmostEqual(f.at(tr.duration)[1].point[0],14.,places=4)
        self.assertTrue(f.at(7.)[1].flags & fusion.WEAK)
        self.assertEqual(len(f.sections),1)
        q = fusion.rotate_phone((1,0,0,0),f.at(4.)[1].yaw)
        self.assertAlmostEqual(rotate(q,(0,1,0))[0],1.)
        self.assertIsNone(fusion.checked_field((0.,0.,600.),None))
        tr.field_at = lambda t:NORTH if t>1.9 else (-25.,0.,0.)
        self.assertIsNone(fusion.field_angle(tr,100))

    def test_personal_profile_and_unchanged_raw_samples(self):
        offset = (220.,-300.,140.)
        raw = (220.,-150.,-60.)
        with tempfile.TemporaryDirectory(dir='.') as tmp:
            filename = Path(tmp)/'test.json'
            self.assertIsNone(magnetometer.load_profile(filename))
            for contents in ('{}','junk','{"radius":0,"device":"fleur-nanohub","offset":[1,2,3]}'):
                filename.write_text(contents)
                self.assertIsNone(magnetometer.load_profile(filename))
            filename.write_text(json.dumps(dict(device='fleur-nanohub',offset=offset,radius=250)))
            profile = magnetometer.load_profile(filename)
        self.assertEqual(fusion.checked_field(raw,profile),(0.,.6,-.8))
        self.assertIsNone(fusion.checked_field(offset,profile))
        tr = walking(24)
        f = build(tr,lambda _:raw,profile=profile)
        self.assertTrue(f.mag_updates)
        self.assertEqual(tr.field_at(1),raw)
        self.assertAlmostEqual(f.at(8.)[1].yaw,0.)

    def test_gps_and_compass_together(self):
        tr = walking(60)
        fixes(tr,1.55,spike=True)
        f = build(tr,lambda _:NORTH)
        self.assertGreater(f.gps_updates,10)
        self.assertGreater(f.mag_updates,10)
        self.assertTrue(any(k&fusion.MAG and k&fusion.GPS for k in f.sections[0].flags))
        self.assertFalse(any(t==12 for t,_ in fusion.good_fixes(tr)))
        end = f.at(tr.duration)[1]
        self.assertGreater(end.point[1],42.)
        self.assertLess(end.point[1],47.)
        self.assertLess(abs(end.point[0]),.01)
        self.assertEqual(len(f.sections),1)

    def test_gps_without_compass_and_invalid_fixes(self):
        tr = walking(60)
        fixes(tr,1.45)
        f = build(tr)
        self.assertGreater(f.gps_updates,0)
        self.assertEqual(f.mag_updates,0)
        self.assertGreater(f.at(tr.duration)[1].point[1],42.)
        pose = fusion.PoseFilter()
        self.assertFalse(pose.gps(0,(0.,0.)))
        self.assertFalse(pose.gps(1,(0.,90.)))
        self.assertEqual((pose.x,pose.y),(0.,0.))

    def test_false_date_blocks_paired_gga_without_changing_local_path(self):
        tr = walking(60)
        expected = build(tr,lambda _:NORTH)
        for i in range(30):
            t = i*10**9
            p = (1.55*i/111195,0.)
            tr.append(t,t,gps=True,point=p)
            tr.append(t+100000000,t+100000000,gps=True,point=p,rmc=(-86400.,1.55))
        path = build(tr,lambda _:NORTH)
        self.assertEqual(path.gps_blocks,[0.])
        self.assertFalse(fusion.good_fixes(tr))
        self.assertTrue(path.gps_blocked(29.))
        self.assertEqual(path.gps_updates,0)
        self.assertGreater(path.mag_updates,0)
        self.assertEqual(path.sections[0].points,expected.sections[0].points)
        self.assertEqual(path.sections[0].yaws,expected.sections[0].yaws)
        self.assertEqual(path.at(9.)[1].flags,fusion.STEP|fusion.MAG)
        self.assertIsNotNone(tr.fix(9.2))

    def test_clock_jump_stale_fix_gap_and_recovery(self):
        tr = walking(140)
        for i in range(70):
            stamp = i*10**9
            # После скачка времени восстановление прерывает потеря фикса.
            p = None if i==22 else (1.5*i/111195,0.)
            tr.append(stamp,stamp,gps=True,point=p,rmc=(-5. if i==10 else 0.,1.5))
        path = build(tr,lambda _:NORTH)
        self.assertEqual(path.gps_blocks,[10.,53.])
        self.assertFalse(path.gps_blocked(9.99))
        self.assertTrue(path.gps_blocked(10.))
        self.assertTrue(path.gps_blocked(52.99))
        self.assertFalse(path.gps_blocked(53.))
        points = [t for t,_ in fusion.good_fixes(tr)]
        self.assertEqual([t for t in points if t>=10][0],53.)
        self.assertTrue(path.at(8.)[1].flags & fusion.GPS)
        self.assertTrue(path.at(60.)[1].flags & fusion.GPS)
        self.assertFalse(any(path.at(i/10)[1].flags & fusion.GPS for i in range(100,530)))
        self.assertGreater(path.at(50.)[1].length,path.at(11.)[1].length)

    def test_motion_consistency_with_and_without_rmc(self):
        for travel,speed,alarm in [(36.,36.,True),(2.,2.,True),(3.,0.,False),(2.,None,True)]:
            with self.subTest(travel=travel,speed=speed):
                tr = Track()
                samples(tr,1200)
                for i in range(23):
                    t = i*10**9
                    tr.append(t,t,gps=True,point=(i*travel/111195,0.),
                              rmc=None if speed is None else (0.,speed))
                f = build(tr)
                self.assertEqual(f.gps_blocked(22.),alarm)
                self.assertEqual(f.at(22.)[1].point,ZERO)
        tr = walking(60)
        fixes(tr,5.)
        self.assertTrue(build(tr).gps_blocked(15.))

    def test_no_alarm_on_loss_and_isolated_jump(self):
        tr = walking(60)
        fixes(tr,1.5,spike=True)
        tr.append(6*10**9,6*10**9,gps=True)
        f = build(tr,lambda _:NORTH)
        self.assertFalse(f.gps_blocks)
        self.assertGreater(f.gps_updates,0)
        self.assertNotIn(6.,[t for t,_ in fusion.good_fixes(tr)])

    def test_shift_persists_and_missing_rmc_delays_recovery(self):
        tr = walking(130)
        for i in range(65):
            t = i*10**9
            point = (i*1.5/111195,0. if i<8 else 1.)
            tr.append(t,t,gps=True,point=point,rmc=None if i==18 else (0.,1.5))
        path = build(tr,lambda _:NORTH)
        self.assertEqual(path.gps_blocks,[9.,49.])
        self.assertTrue(path.at(55.)[1].flags & fusion.GPS)
        self.assertLess(path.at(55.)[1].length,90)

    def test_filter_consistency(self):
        pose = fusion.PoseFilter()
        pose.compass(pi-.01)
        self.assertTrue(pose.compass(-pi+.01))
        self.assertFalse(pose.compass(0.))
        for i in range(200):
            pose.predict((.1,.2,.0),.01,.2)
            pose.compass(pi-.005)
            pose.update(0,.01,4.)
            self.assertGreater(pose.p[0][0],0)
            self.assertAlmostEqual(pose.p[0][1],pose.p[1][0])
        self.assertLess(hypot(pose.x,pose.y),50)


if __name__=='__main__':
    unittest.main()
