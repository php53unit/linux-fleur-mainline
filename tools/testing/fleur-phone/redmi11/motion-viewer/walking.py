"""Оценка шагов, пути и горизонтального смещения по инерциальным данным."""
from array import array
from bisect import bisect_right
from dataclasses import dataclass
from math import hypot, isfinite

from domain import MAX_GAP, rotate

STEP_GAP = 1.12


def detect_steps(times, values, flags, cancelled=lambda:False):
    """Индексы максимумов в сериях из четырёх и более ритмичных колебаний."""
    result = array('I')
    run = []
    low = high = peak = valley = 0.
    candidate = None
    last = None
    for i,t in enumerate(times):
        if i % 16384 == 0 and cancelled():
            return None
        if not flags[i]:
            last = None
            continue
        k = 7*i+4
        # Модуль сохраняется при повороте телефона в руке.
        a = hypot(values[k],values[k+1],values[k+2])
        if last is None or not 0 < t-last <= MAX_GAP:
            run.clear()
            low = high = a
            peak = valley = 0.
            candidate = None
            last = t
            continue
        dt = t-last
        last = t
        low += (a-low)*dt/(.045+dt)
        high += (a-high)*dt/(.42+dt)
        v = low-high
        valley = min(valley,v)
        if v > peak:
            peak, candidate = v,i
        if v >= 0 or candidate is None:
            continue
        j = candidate
        amplitude = peak-valley
        valid = peak >= .48 and amplitude >= .95 and t-times[j] <= .38
        peak, valley, candidate = 0.,v,None
        if not valid:
            continue
        if run:
            interval = times[j]-times[run[-1]]
            if interval < .30:
                continue
            if interval > STEP_GAP:
                run.clear()
            elif len(run) >= 2:
                previous = times[run[-1]]-times[run[-2]]
                if abs(interval-previous) > .32*max(previous,interval):
                    run[:] = run[-1:]
        run.append(j)
        if len(run)==4:
            # Первый максимум может уже завершать предыдущую серию другого темпа.
            result.extend(run[1:] if result and run[0] == result[-1] else run)
        elif len(run)>4:
            result.append(j)
            del run[0]
    return result


def direction(q, gyro, field):
    """Верх телефона в горизонтальной плоскости. X вправо, Y вперёд."""
    fx,fy,_ = rotate(q,(0.,1.,0.))
    length = hypot(fx,fy)
    if length < .25:
        return None,'unknown'
    fx,fy = fx/length,fy/length
    if field and all(isfinite(v) for v in field) and 15 <= hypot(*field) <= 80:
        # Компенсация наклона. Магнитные оси должны совпадать с осями IMU.
        x,y,_ = rotate(q,field)
        norm = hypot(x,y)
        if norm >= 5:
            return ((fx*y-fy*x)/norm,(fx*x+fy*y)/norm),'magnetic'
    if gyro:
        return (fx,fy),'relative'
    return None,'unknown'


@dataclass
class Leg:
    first: int
    source: str
    points: list


class Walk:
    def __init__(self, track, field_at, compass=None):
        self.times = [track.times[i] for i in track.steps]
        self.legs = []
        self.starts = []
        previous = None
        for n,i in enumerate(track.steps):
            t = self.times[n]
            q = track.values[7*i:7*i+4]
            vector = compass(i) if compass else None
            if vector:
                source = 'magnetic'
            else:
                vector, source = direction(q,track.flags[i]>=2,field_at(t))
            if (previous is None or t-previous > STEP_GAP or source != leg.source
                    or self._gap(track,i,n,source)):
                leg = Leg(n,source,[(0.,0.)])
                self.legs.append(leg)
                self.starts.append(t)
                base = vector
            if vector:
                x,y = vector
                if source == 'relative':
                    x,y = x*base[1]-y*base[0], x*base[0]+y*base[1]
                a,b = leg.points[-1]
                leg.points.append((a+x,b+y))
            previous = t

    @staticmethod
    def _gap(track,i,n,source):
        previous = track.steps[n-1]
        need = 2 if source == 'relative' else 1
        return any(track.flags[j] < need or not 0 < track.times[j]-track.times[j-1] <= MAX_GAP
                   for j in range(previous+1,i+1))

    def at(self, t):
        count = bisect_right(self.times,t)
        index = bisect_right(self.starts,t)-1
        if index < 0:
            return 0,None,0
        leg = self.legs[index]
        return count,leg,count-leg.first

    def ended(self,t,count):
        return count > 0 and t-self.times[count-1] > STEP_GAP
