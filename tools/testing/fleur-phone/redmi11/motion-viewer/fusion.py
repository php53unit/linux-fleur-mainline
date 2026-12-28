"""Непрерывный локальный путь по IMU, шагам, магнитному полю и GPS."""
from array import array
from bisect import bisect_left, bisect_right
from collections import deque
from dataclasses import dataclass
from math import atan2, cos, dist, hypot, isfinite, pi, radians, sin, sqrt

from domain import G, GPS_TIMEOUT, MAX_GAP, ZERO, corrected_motion, distance, rotate
from walking import STEP_GAP, direction

# Младшие биты задают способ перемещения, старшие — принятые поправки.
REST, HAND, STEP, INERTIAL, HOLD = range(5)
MAG, GPS, WEAK = 8,16,32
SOURCE = 7
GPS_RECOVERY = 30.


def wrap(angle):
    return (angle+pi)%(2*pi)-pi


def turn(x,y,angle):
    c,s = cos(angle),sin(angle)
    return c*x-s*y,s*x+c*y


def rotate_phone(q,yaw):
    """Доворачиваем уже выровненный по вертикали телефон вместе с путём."""
    c,s = cos(yaw/2),sin(yaw/2)
    w,x,y,z = q
    return c*w-s*z,c*x-s*y,c*y+s*x,c*z+s*w


class PoseFilter:
    """EKF для X, Y и поправки к курсу гироскопа. Z оценивается отдельно."""
    def __init__(self):
        self.x = self.y = self.z = self.yaw = 0.
        self.p = [[.01,0.,0.],[0.,.01,0.],[0.,0.,radians(20)**2]]
        self.magnetic = False
        self.reference = None
        self.alignment = None
        self.last_fix = -1.

    def predict(self,delta,variance,dt):
        x,y = turn(*delta[:2],self.yaw)
        self.x += x
        self.y += y
        self.z += delta[2]
        # Якобиан поворота приращения по углу равен (-y, x).
        p = self.p
        p[2][2] = min(pi**2,p[2][2]+radians(.6)**2*dt)
        for j in range(3):
            p[0][j] -= y*p[2][j]
            p[1][j] += x*p[2][j]
        for row in p:
            row[0] -= y*row[2]
            row[1] += x*row[2]
        p[0][0] += variance
        p[1][1] += variance

    def update(self,axis,residual,variance):
        p = self.p
        denom = p[axis][axis]+variance
        gain = [row[axis]/denom for row in p]
        self.x += gain[0]*residual
        self.y += gain[1]*residual
        self.yaw = wrap(self.yaw+gain[2]*residual)
        row = p[axis][:]
        for i in range(3):
            for j in range(3):
                p[i][j] -= gain[i]*row[j]

    def compass(self,angle):
        if angle is None:
            return False
        # При позднем появлении поля сохраняем ранее выбранные локальные оси.
        if not self.magnetic:
            if self.x == self.y == 0. and self.reference is None:
                self.yaw = angle
                self.p[2][2] = radians(8)**2
            self.field_zero = wrap(angle-self.yaw)
            self.magnetic = True
        innovation = wrap(angle-self.field_zero-self.yaw)
        if abs(innovation) > radians(32):
            return False
        self.update(2,innovation,radians(12)**2)
        return True

    def gps(self,t,fix):
        if self.reference is None or t-self.last_fix > 8:
            self.reference = fix,self.x,self.y
            self.last_fix = t
            self.alignment = -self.field_zero if self.magnetic else None
            return False
        self.last_fix = t
        (lat,lon),x,y = self.reference
        east = 6371000*wrap(radians(fix[1]-lon))*cos(radians(lat))
        north = 6371000*radians(fix[0]-lat)
        if self.alignment is None:
            # Без компаса локальные оси произвольны. Для их привязки нужен
            # базис длиннее типичного разброса соседних точек GPS.
            ground,local = hypot(east,north),hypot(self.x-x,self.y-y)
            if ground < 8 or local < 6 or not .5 < ground/local < 2:
                return False
            self.alignment = atan2(self.y-y,self.x-x)-atan2(north,east)
        dx,dy = turn(east,north,self.alignment)
        error = hypot(x+dx-self.x,y+dy-self.y)
        if error > min(30,3*sqrt(16+self.p[0][0]+self.p[1][1])):
            return False
        self.update(0,x+dx-self.x,16.)
        self.update(1,y+dy-self.y,16.)
        return True


def gps_samples(track):
    # GGA и RMC приходят парой с небольшой задержкой. Проверяем их вместе,
    # чтобы координата GGA не успела попасть в расчёт до проверки часов RMC.
    i = 0
    while i<len(track.events):
        t,point = track.events[i]
        meta = None
        jump = False
        while i<len(track.events) and track.events[i][0]-t < .4:
            stamp,p = track.events[i]
            if p is None or not all(isfinite(v) for v in p):
                point = None
            if stamp in track.rmc:
                meta = track.rmc[stamp]
            jump |= stamp in track.jumps
            i += 1
        yield t,point,meta,jump


def motion_conflict(track,start,end,metres,stride):
    """Проверяем избыток смещения с запасом на шум GPS и разброс шага."""
    if metres<=10:
        return False
    a = bisect_left(track.times,start)
    b = bisect_right(track.times,end)
    if b<=a or track.times[b-1]-track.times[a] < end-start-MAX_GAP:
        return False
    steps = bisect_left(track.steps,b)-bisect_left(track.steps,a)
    if steps:
        return metres > 10+1.6*steps*stride
    # Динамичный перенос без шагов не считаем доказательством подмены.
    return track.flags.count(3,a,b) >= .9*(b-a)


def good_fixes(track,blocks=None,stride=.7,cancelled=lambda:False):
    """Допустимые поправки и, по запросу, чередующиеся границы запрета GPS."""
    if blocks is None:
        blocks = []
    result = []
    window = deque()
    count = 0
    clean = None
    previous_offset = None
    for i,(t,point,meta,jump) in enumerate(gps_samples(track)):
        if i%1024==0 and cancelled():
            return []
        if point is None or (window and t-window[-1][0]>GPS_TIMEOUT):
            window.clear()
            count = 0
            previous_offset = clean = None
        if point is None:
            continue
        offset,speed = meta or (None,None)
        suspect = offset is not None and (abs(offset)>10 or
                  (previous_offset is not None and abs(offset-previous_offset)>2))
        previous_offset = offset if offset is not None and abs(offset)<=10 else None
        while window and t-window[0][0]>10:
            window.popleft()
        fast = speed is not None and speed>8
        # Одиночный выброс отбрасываем. Следующую точку сравниваем с
        # маршрутом до скачка, чтобы отличить устойчивый сдвиг от возврата.
        if window and not jump:
            last,p = window[-1]
            fast |= distance(point,p)>3+4*(t-last)
            start,origin = window[0]
            travel = distance(point,origin)
            if speed is not None and speed>8:
                travel = max(travel,speed*(t-last))
            # В помещении координаты могут дрейфовать на десятки метров
            # даже при нулевой скорости RMC. Учитываем разброс таких замеров.
            if speed is None or speed>=1.2 or travel>40:
                suspect |= motion_conflict(track,start,t,travel,stride)
        if not jump:
            window.append((t,point))
        if suspect and len(blocks)%2==0:
            blocks.append(t)
        if suspect or jump or fast or (meta is not None and offset is None):
            count = 0
            clean = None
            if suspect:
                window.clear()
            continue
        count += 1
        if len(blocks)%2:
            if track.rmc and meta is None:
                clean = None
                continue
            if clean is None:
                clean = t
            if t-clean < GPS_RECOVERY:
                continue
            blocks.append(t)
        if count>=3:
            result.append((t,point))
    return result


def checked_field(field,profile):
    if not field:
        return None
    if profile:
        offset,radius = profile
        # Радиус измеренной сферы нужен для отбраковки помех. Абсолютный
        # масштаб поля аппаратно не подтверждён, для курса достаточно направления.
        vector = tuple((v-b)/radius for v,b in zip(field,offset))
        if .85 <= hypot(*vector) <= 1.15:
            return vector
    if 15 <= (norm:=hypot(*field)) <= 80:
        return tuple(v/50 for v in field)
    return None


def field_angle(track,i,profile=None,first=0):
    """Проверяем три направления поля после компенсации наклона и поворота."""
    angles = []
    norms = []
    t = track.times[i]
    for lag in (0.,.12,.24):
        j = bisect_right(track.times,t-lag,0,i+1)-1
        if j < first or track.flags[j]<2 or t-lag-track.times[j] > MAX_GAP:
            return None
        field = checked_field(track.field_at(track.times[j]),profile)
        if not field:
            return None
        x,y,_ = rotate(track.values[7*j:7*j+4],field)
        if hypot(x,y)<.1:
            return None
        norms.append(hypot(*field))
        angles.append(atan2(x,y))
    if max(norms)-min(norms)>.12 or any(abs(wrap(a-angles[0]))>radians(12) for a in angles):
        return None
    return angles[0]


def compass_step(track,i,profile):
    """Направление верха телефона в осях восток, магнитный север."""
    forward,_ = direction(track.values[7*i:7*i+4],True,None)
    if forward is None:
        return None
    # Короткую помеху у пика ускорения перекрывает поворот гироскопа.
    # Через разрыв IMU переносить привязку магнитного севера нельзя.
    t = track.times[i]
    for j in range(i,-1,-1):
        if t-track.times[j]>1.5 or track.flags[j]<2:
            break
        if j<i and track.times[j+1]-track.times[j]>MAX_GAP:
            break
        angle = field_angle(track,j,profile)
        if angle is not None:
            return turn(*forward,angle)
    return None


class StepLeg:
    """Смещения в метрах от последней проверенной точки до возврата GPS."""
    def __init__(self,anchor,start,end):
        self.anchor,self.start,self.end = anchor,start,end
        self.times = []
        self.offsets = [(0.,0.)]
        self.gap = 0. if anchor<0 else float('inf')

    def count(self,t):
        return bisect_right(self.times,t)

    def build(self,track,stride,profile,cancelled):
        times = track.times
        a = bisect_right(times,self.anchor)
        b = bisect_left(times,self.end)
        for j in range(a,b):
            if j%8192==0 and cancelled():
                return
            if (track.flags[j]<2 or times[j]-(times[j-1] if j>a else self.anchor)>MAX_GAP):
                self.gap = min(self.gap,times[j])
                break
        for n in range(bisect_left(track.steps,a),bisect_left(track.steps,b)):
            if n%128==0 and cancelled():
                return
            i = track.steps[n]
            step = compass_step(track,i,profile)
            if step is None:
                continue
            x,y = self.offsets[-1]
            self.offsets.append((x+step[0]*stride,y+step[1]*stride))
            self.times.append(times[i])


class MapPath:
    """Географическая опора карты и интервалы счисления по шагам."""
    def __init__(self,track,stride,profile,previous=None,cancelled=lambda:False):
        self.stride = stride
        self.blocks = []
        self.fixes = good_fixes(track,self.blocks,stride,cancelled)
        self.legs = []
        self.breaks = set()
        # У отдельного файла точка отсчёта может находиться в том же дне до него.
        if previous and (not self.fixes or (track.steps and track.times[track.steps[0]]<self.fixes[0][0])):
            anchor = previous()
            if anchor and anchor[0]<0:
                self.fixes.insert(0,anchor)
        for i,(t,_) in enumerate(self.fixes):
            if cancelled():
                return
            end = self.fixes[i+1][0] if i+1<len(self.fixes) else float('inf')
            # Первая отклонённая пара GGA/RMC либо тайм-аут при молчании.
            j = bisect_left(track.gps_times,t+.4)
            start = min(t+GPS_TIMEOUT,track.gps_times[j] if j<len(track.gps_times) else end)
            if t<0:
                start = 0.
            if start>=end or start>track.duration:
                continue
            self.breaks.add(end)
            leg = StepLeg(t,start,end)
            leg.build(track,stride,profile,cancelled)
            self.legs.append(leg)
        self.starts = [leg.start for leg in self.legs]

    def at(self,t):
        i = bisect_right(self.starts,t)-1
        if i>=0 and t<self.legs[i].end:
            return self.legs[i]
        return None

    def blocked(self,t):
        return bisect_right(self.blocks,t)%2==1


@dataclass(frozen=True)
class Estimate:
    point: tuple
    yaw: float
    length: float
    speed: float
    flags: int
    index: int


class Section:
    """Один непрерывный отрезок записи. Храним только узлы пути."""
    def __init__(self,start):
        self.times = array('d',[start])
        self.points = array('d',ZERO)
        self.lengths = array('d',[0.])
        self.yaws = array('d',[0.])
        self.flags = bytearray([REST])
        self.steps = array('I')

    def point(self,i):
        return tuple(self.points[3*i:3*i+3])

    def append(self,t,pose,flags):
        if t<=self.times[-1]:
            return
        pos = pose.x,pose.y,pose.z
        self.lengths.append(self.lengths[-1]+dist(pos,self.points[-3:]))
        self.points.extend(pos)
        self.yaws.append(pose.yaw)
        self.flags.append(flags)
        self.times.append(t)

    def at(self,t):
        i = bisect_right(self.times,t)-1
        a = self.point(i)
        if i+1 == len(self.times):
            return Estimate(a,self.yaws[i],self.lengths[i],0.,self.flags[i],i)
        dt = self.times[i+1]-self.times[i]
        fraction = (t-self.times[i])/dt
        b = self.point(i+1)
        p = tuple(x+(y-x)*fraction for x,y in zip(a,b))
        yaw = self.yaws[i]+wrap(self.yaws[i+1]-self.yaws[i])*fraction
        d = self.lengths[i+1]-self.lengths[i]
        return Estimate(p,yaw,self.lengths[i]+d*fraction,d/dt,self.flags[i+1],i)


def intervals(track,cancelled):
    """Разрываем отсчёт только при потере IMU, а не при каждой остановке."""
    first = free = None
    windows = []
    times = track.times
    for i,flag in enumerate(track.flags):
        if i%8192==0 and cancelled():
            return
        if first is not None and (flag<2 or not 0<times[i]-times[i-1]<=MAX_GAP):
            if free is not None:
                windows.append((max(first,free-1),i-1,HOLD))
            yield first,i-1,windows
            first = free = None
            windows = []
        if flag<2:
            continue
        if first is None:
            first = i
        if track.segments[i]:
            if free is not None:
                windows.append((max(first,free-1),i,INERTIAL if free>first else HOLD))
                free = None
        elif free is None:
            free = i
    if first is not None:
        if free is not None:
            windows.append((max(first,free-1),len(times)-1,HOLD))
        yield first,len(times)-1,windows


def actions(track,first,last,windows):
    times = track.times
    for k in range(bisect_left(track.move_times,times[first]),len(track.moves)):
        move = track.moves[k]
        if move[0]>last:
            break
        windows.append((*move[:2],HAND | (WEAK if track.large_correction(move) else 0)))
    steps = track.steps[bisect_left(track.steps,first):bisect_right(track.steps,last)]
    walks = []
    for k,i in enumerate(steps):
        if k and times[i]-times[steps[k-1]]<=STEP_GAP:
            walks[-1][1] = i
        else:
            # Начало первого шага предшествует его максимуму ускорения.
            left = bisect_left(times,times[i]-.4,first,i)
            walks.append([left,i,STEP])
    # В зоне шагов не складываем два независимых расчёта одной дистанции.
    result = list(walks)
    k = 0
    for a,b,kind in sorted(windows):
        while k<len(walks) and walks[k][1]<=a:
            k += 1
        if k<len(walks) and walks[k][0]<b:
            j = k
            while j<len(walks) and walks[j][0]<b:
                if times[walks[j][0]]-times[a] > STEP_GAP:
                    result.append((a,walks[j][0],HOLD))
                a = max(a,walks[j][1])
                j += 1
            if times[b]-times[a] > STEP_GAP:
                result.append((a,b,HOLD))
        elif b>a:
            result.append((a,b,kind))
    return sorted(result,key=lambda part:part[0])


def hand_deltas(track,a,b,kind):
    """Короткий перенос из кэша либо более длинный между подтверждёнными остановками."""
    times = track.times
    if kind & SOURCE == HAND:
        origin = track.position(a)
        points = [tuple(x-y for x,y in zip(track.position(i),origin)) for i in range(a+1,b+1)]
    else:
        duration = times[b]-times[a]
        # Без шагов и внешней опоры ошибка двойного интегрирования быстро растёт.
        if duration>20:
            yield b,ZERO,HOLD
            return
        v = track.values
        samples = [(times[i],(v[7*i+4],v[7*i+5],v[7*i+6]-G)) for i in range(a,b+1)]
        points,correction = corrected_motion(samples)
        reach = max(hypot(*p) for p in points)
        if reach<.01 or reach>3*duration or correction>max(.5,2*reach):
            yield b,ZERO,HOLD
            return
        kind |= WEAK
    previous = ZERO
    for i in range(a+1,b+1):
        if i==b or (i-a)%5==0:
            p = points[i-a-1]
            yield i,tuple(x-y for x,y in zip(p,previous)),kind
            previous = p


def step_deltas(track,a,b,stride):
    times = track.times
    for i in track.steps[bisect_right(track.steps,a):bisect_right(track.steps,b)]:
        forward,_ = direction(track.values[7*i:7*i+4],True,None)
        if forward is None:
            yield i,ZERO,HOLD
            a = i
            continue
        # Без высотной опоры из шага восстанавливаем только локальное колебание Z.
        # Убираем среднюю скорость, чтобы ошибка высоты не копилась от шага к шагу.
        z = [(times[j],(0.,0.,track.values[7*j+6]-G)) for j in range(a,i+1)]
        vertical,_ = corrected_motion(z)
        previous = ZERO
        for j in range(a+1,i+1):
            if j!=i and (j-a)%6:
                continue
            u = (times[j]-times[a])/(times[i]-times[a])
            height = vertical[j-a-1][2]-u*vertical[-1][2]
            current = (forward[0]*stride*u,forward[1]*stride*u,max(-.2,min(.2,height)))
            yield j,tuple(x-y for x,y in zip(current,previous)),STEP
            previous = current
        a = i


class Continuous:
    def __init__(self,stride,profile=None):
        self.stride = stride
        self.profile = profile
        self.sections = []
        self.beginnings = []
        self.starts = []
        self.gps_blocks = []
        self.gps_updates = self.mag_updates = self.rejected = 0

    def gps_blocked(self,t):
        return bisect_right(self.gps_blocks,t)%2 == 1

    def at(self,t):
        k = bisect_right(self.beginnings,t)-1
        if k<0 or t>self.sections[k].times[-1]:
            return None,None
        part = self.sections[k]
        return part,part.at(t)

    def build(self,track,cancelled=lambda:False):
        fixes = good_fixes(track,self.gps_blocks,self.stride,cancelled)
        fix_times = [t for t,_ in fixes]
        times = track.times
        for first,last,windows in intervals(track,cancelled):
            section = Section(times[first])
            self.sections.append(section)
            self.beginnings.append(times[first])
            pose = PoseFilter()
            checked = used = gps_used = -10.
            for a,b,method in actions(track,first,last,windows):
                if cancelled():
                    return None
                section.append(times[a],pose,REST)
                if method == HOLD:
                    section.append(times[b],pose,HOLD)
                    continue
                if method == STEP:
                    foot = bisect_right(track.steps,a)
                    controls = step_deltas(track,a,b,self.stride)
                else:
                    controls = hand_deltas(track,a,b,method)
                started = False
                for i,delta,flags in controls:
                    if cancelled():
                        return None
                    t = times[i]
                    if method==STEP and i==track.steps[foot]:
                        if flags!=HOLD:
                            section.steps.append(len(section.times))
                        foot += 1
                    if flags == HOLD:
                        section.append(t,pose,HOLD)
                        continue
                    if not started:
                        self.starts.append(times[a])
                        started = True
                    if t-checked>=.35:
                        checked = t
                        angle = field_angle(track,i,self.profile,first)
                        if pose.compass(angle):
                            self.mag_updates += 1
                            used = t
                        elif track.field_at(t) is not None:
                            self.rejected += 1
                    if t-used<=.6:
                        flags |= MAG
                    noise = .12 if method==STEP else .05 if flags & WEAK else .01
                    pose.predict(delta,noise**2,t-section.times[-1])
                    j = bisect_right(fix_times,t)-1
                    if self.gps_blocked(t):
                        gps_used = -10.
                    elif (j>=0 and fix_times[j]>=times[first] and t-fix_times[j]<=1.5
                            and fix_times[j]>pose.last_fix):
                        if pose.gps(*fixes[j]):
                            self.gps_updates += 1
                            gps_used = t
                    if t-gps_used<=1.2:
                        flags |= GPS
                    if method==STEP and not flags & (MAG|GPS):
                        flags |= WEAK
                    section.append(t,pose,flags)
            section.append(times[last],pose,REST)
        return None if cancelled() else self
