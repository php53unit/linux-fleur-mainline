"""Ортографическая проекция комнаты и объёмной модели телефона в Cairo."""
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from itertools import cycle
from math import atan2, ceil, cos, degrees, hypot, pi, sin, sqrt

from domain import add, forces, mul, rotate
from walking import direction
import fusion

MINT = '#54e3bf'
GOLD = '#ffbd68'
BLUE = '#76b7ff'
INK = '#e7f1f6'
MUTED = '#a2b7c6'
BG = '#111d28'


def color(cr, hexcode, alpha=1):
    cr.set_source_rgba(*(int(hexcode[i:i+2], 16)/255 for i in (1, 3, 5)), alpha)


def text(cr, x, y, value, size=12, fill=INK, align=.5, bold=False):
    cr.select_font_face('Sans', 0, int(bold))
    cr.set_font_size(size)
    width = cr.text_extents(value).width
    color(cr, fill)
    cr.move_to(x-width*align, y)
    cr.show_text(value)


def line(cr, points, stroke, width=1, opacity=1):
    cr.new_path()
    for p in points:
        cr.line_to(*p)
    color(cr, stroke, opacity)
    cr.set_line_width(width)
    cr.stroke()


def polygon(cr, points, fill, border=None, opacity=1):
    cr.new_path()
    for p in points:
        cr.line_to(*p)
    cr.close_path()
    color(cr, fill, opacity)
    cr.fill_preserve()
    if border:
        color(cr, border)
        cr.set_line_width(1)
        cr.stroke()
    else:
        cr.new_path()


def dot(cr, p, radius, fill, alpha=1):
    cr.arc(*p, radius, 0, 2*pi)
    color(cr, fill, alpha)
    cr.fill()


def arrow(cr, start, end, fill):
    x, y = end
    dx, dy = x-start[0], y-start[1]
    size = min(10, hypot(dx, dy)*.42)
    if size < 1:
        dot(cr, end, 3, fill)
        return
    angle = atan2(dy, dx)
    line(cr, [start, end], '#0c1824', 5, .68)
    line(cr, [start, end], fill, 2.6)
    polygon(cr, [end]+[(x-size*cos(angle+a), y-size*sin(angle+a)) for a in (-.45, .45)], fill)


@dataclass
class Room:
    dimensions: tuple = (4., 3., 2.7)
    origin: tuple = (2., 1.5, 1.2)
    mass: float = 180.
    stride: float = .70

    def location(self, frame):
        if frame.position is None:
            return None
        return add(self.origin, frame.position)

    def inside(self, point):
        return all(0 <= x <= length for x, length in zip(point, self.dimensions))


class Camera:
    def __init__(self):
        self.yaw, self.pitch, self.zoom = .57, .52, 1.

    def prepare(self, dims, center, width, height):
        self.c, self.s = cos(self.yaw), sin(self.yaw)
        self.cp, self.sp = cos(self.pitch), sin(self.pitch)
        x, y, z = dims
        # При нескольких сериях поле одной сетки может быть меньше
        # стандартных полей по краям. Сохраняем заданное увеличение.
        self.scale = self.zoom*min((width-min(36,width*.25))/(abs(self.c)*x+abs(self.s)*y),
                                   (height-min(38,height*.35))/(self.sp*(abs(self.s)*x+abs(self.c)*y)+self.cp*z))
        self.cx, self.cy = width/2, height/2
        mid = mul(dims, .5)
        weight = 1-1/self.zoom
        self.center = add(mul(mid, 1-weight), mul(center, weight))

    def __call__(self, point):
        x, y, z = add(point, mul(self.center, -1))
        return (self.cx + self.scale*(self.c*x + self.s*y),
                self.cy - self.scale*((-self.s*x + self.c*y)*self.sp + z*self.cp))

    def depth(self, v):
        x, y, z = v
        return (self.s*x-self.c*y)*self.cp+z*self.sp


def room_grid(cr, cam, dims, step=.5):
    x, y, z = dims
    far_x, far_y = (0 if cam.s > 0 else x), (y if cam.c > 0 else 0)
    for pts, fill in [
        ([(far_x,0,0),(far_x,y,0),(far_x,y,z),(far_x,0,z)], '#192e3d'),
        ([(0,far_y,0),(x,far_y,0),(x,far_y,z),(0,far_y,z)], '#1c3343'),
        ([(0,0,0),(x,0,0),(x,y,0),(0,y,0)], '#253f50')
    ]:
        polygon(cr, [cam(p) for p in pts], fill, '#466172')
    for a, b, limit in [((1,0,0),(0,1,0),x), ((0,1,0),(1,0,0),y)]:
        extent, far = (y, far_y) if a[0] else (x, far_x)
        for i in range(1,ceil(limit/step)):
            p = mul(a,i*step)
            line(cr,[cam(p), cam(add(p,mul(b,extent)))], '#7da1b2', .8, .36 if i%2 == 0 else .18)
            if i%2 == 0:
                p = add(p, mul(b,far))
                line(cr,[cam(p), cam(add(p,(0,0,z)))], '#7093a8', .7, .28)
    for i in range(1,ceil(z/(2*step))):
        level = 2*i*step
        line(cr,[cam((far_x,y-far_y,level)),cam((far_x,far_y,level)),cam((x-far_x,far_y,level))],
             '#7093a8', .7, .32)


def phone(cr, cam, center, q, length):
    # Грани рисуются от дальних к ближним. Размер модели увеличен для читаемости.
    def project(x, y, z):
        return cam(add(center, mul(rotate(q, (x, y, z)), length)))
    def face(z, x=.237, y=.5):
        return [project(i*x, j*y, z) for i,j in ((-1,-1),(1,-1),(1,1),(-1,1))]
    front, back = face(.034), face(-.034)
    sides = []
    for i, n in enumerate(((0,-1,0),(1,0,0),(0,1,0),(-1,0,0))):
        j = (i+1)%4
        depth = cam.depth(rotate(q, n))
        sides.append((depth, [front[i],front[j],back[j],back[i]]))
    for depth, pts in sorted(sides):
        polygon(cr, pts, '#9eb7c8' if depth > .4 else '#67869a', '#aec5d3')
    if cam.depth(rotate(q,(0,0,1))) > 0:
        polygon(cr, front, '#0b1621', '#c9e4f3')
        polygon(cr, face(.035, .212, .464), '#106c7a')
        polygon(cr, [project(a,b,.036) for a,b in [(-.212,-.464),(.212,-.464),(.212,.03),(-.212,-.2)]], '#115064')
        line(cr, [project(-.07,-.42,.037),project(.07,-.42,.037)], INK, 1.8)
        dot(cr, project(0,.42,.037), 2.3,'#061521')
    else:
        polygon(cr, back, '#9fbccc', '#d3e4ef')
        for y in (.34, .18):
            dot(cr, project(.13,y,-.036), length*cam.scale*.065, '#112834')


def draw(cr, width, height, room, cam, track, t, frame):
    color(cr, BG)
    cr.paint()
    location = room.location(frame) if frame else None
    center = location if location and room.inside(location) else room.origin
    cam.prepare(room.dimensions, center, width, height)
    room_grid(cr, cam, room.dimensions)
    if not frame:
        text(cr, width/2, height/2, 'Нет данных акселерометра', 14)
        return
    if location and not room.inside(location):
        location = None
    if location:
        i = bisect_right(track.times, t)-1
        trail = []
        for j in range(i, max(-1,i-250), -3):
            if track.segments[j] != frame.segment:
                break
            trail.append(cam(add(room.origin,track.positions[3*j:3*j+3])))
        line(cr, trail, GOLD, 2, .85)
    origin = cam(center)
    foot = cam((center[0],center[1],0))
    cr.save()
    cr.translate(*foot)
    cr.scale(1, cam.sp)
    dot(cr, (0,0), min(34,cam.scale*.35), '#071018', .42)
    cr.restore()
    cr.set_dash((3,4))
    line(cr, [origin,foot], INK, 1, .7)
    cr.set_dash(())
    dot(cr, foot, 3, GOLD if location else MUTED)
    length = min(145, max(48, min(width,height)*.32*cam.zoom**.5))
    phone(cr, cam, center, frame.rotation, length/cam.scale)
    vectors = forces(frame.specific,room.mass)
    for i,(v,fill) in enumerate(zip(vectors,(BLUE,MINT,GOLD))):
        if hypot(*v) < .0001:
            continue
        # Два масштаба, чтобы видеть слабую результирующую на фоне силы тяжести.
        k = min(min(width,height)*.29/hypot(*v), min(width,height)*(.78 if i==2 else .13))
        arrow(cr, origin, cam(add(center, mul(v, k/cam.scale))), fill)
    dot(cr, origin, 3, INK)
    axes(cr,cam,height)
    if cam.zoom == 1:
        text(cr,width-12,height-11,'Сетка 0,5 м',11,MUTED,1)


def axes(cr,cam,height):
    for p, label, fill in [((1,0,0),'X',GOLD),((0,1,0),'Y',MINT),((0,0,1),'Z',BLUE)]:
        dx,dy = cam(add(cam.center,mul(p,18/cam.scale)))
        dx,dy = dx-cam.cx,dy-cam.cy
        line(cr, [(35,height-33),(35+dx,height-33+dy)], fill, 1.5)
        text(cr,35+1.45*dx,height-30+1.45*dy,label,10,fill)


def grid_step(minimum, start):
    value = start
    for factor in cycle((2.,2.5,2.)):
        if value >= minimum:
            return value
        value *= factor


@dataclass(frozen=True)
class SeriesPanel:
    """Касание видимой части сетки открывает исходную серию целиком."""
    rect: tuple
    interval: tuple

    def contains(self,x,y):
        left,top,w,h = self.rect
        return left<=x<left+w and top<=y<top+h


def panels(cr,w,h,series,empty):
    """У независимых серий разные начала координат. Каждой даём свою сетку."""
    count = len(series)
    if not count:
        text(cr,w/2,h/2,empty,14)
        return
    if count==1:
        yield series[0],(0,0,w,h),''
        return
    cols = min(count,max(1,ceil(sqrt(count*w/h))))
    rows = ceil(count/cols)
    compact = w/cols<76 or h/rows<70
    top = 22 if compact else 0
    if compact:
        text(cr,8,15,f'Серий в интервале  ·  {count}',12,INK,0)
    for i,item in enumerate(series):
        row,col = divmod(i,cols)
        width,height = w/min(cols,count-row*cols),(h-top)/rows
        cr.save()
        x,y = col*width,top+row*height
        cr.translate(x,y)
        cr.rectangle(0,0,width,height)
        cr.clip()
        if col:
            line(cr,[(0,0),(0,height)],'#466172',2)
        if row:
            line(cr,[(0,0),(width,0)],'#466172',2)
        yield item,(x,y,width,height),'' if compact else f'{i+1}/{count}'
        cr.restore()


def path_grid(cr,w,h,cam,points,position,on_floor=False):
    bounds = [(min(a),max(a)) for a in zip(*points)]
    step = grid_step(max(b-a for a,b in bounds)/7,.01)
    dims = tuple(max(n*step,b-a+2*step) for n,(a,b) in zip((5,5,3),bounds))
    offset = tuple((d-a-b)/2 for d,(a,b) in zip(dims,bounds))
    if on_floor:
        offset = (*offset[:2],0.)
    center = add(offset,position) if position is not None else None
    cam.prepare(dims,center or mul(dims,.5),w,h)
    if min(w,h)<76:
        step *= 3
    room_grid(cr,cam,dims,step)
    if center is not None:
        foot = cam((center[0],center[1],0))
        cr.set_dash((3,4))
        line(cr,[cam(center),foot],INK,1,.7)
        dot(cr,foot,2.5,BLUE)
        cr.set_dash(())
    return center,offset,step


def path_marker(cr,w,h,cam,center,q,title,step,number=''):
    if center is not None and q is not None:
        size = min(86,max(28,min(w,h)*.20*cam.zoom**.5),min(w,h)*.45)
        phone(cr,cam,center,q,size/cam.scale)
        dot(cr,cam(center),3,INK)
    if w>=260 and h>=110:
        axes(cr,cam,h)
    if min(w,h)<70:
        return
    scale = f'{step*100:g} см' if step<1 else f'{step:g} м'
    if number:
        title = number+' · '+title if w>=360 else number
    elif w<220:
        return
    text(cr,8,16,title,12,INK,0)
    space = w-cr.text_extents(title).width-24
    if space>=cr.text_extents(scale).width:
        text(cr,w-8,16,('Сетка ' if space>=cr.text_extents('Сетка '+scale).width else '')+scale,11,MUTED,1)


def continuous_parts(path,t,interval):
    if interval is None:
        part,_ = path.at(t)
        return [(part,part.times[0],part.times[-1])] if part else []
    left,right = interval
    first = max(0,bisect_right(path.beginnings,left)-1)
    last = bisect_right(path.beginnings,right)
    return [(p,max(left,p.times[0]),min(right,p.times[-1]))
            for p in path.sections[first:last] if p.times[-1]>=left]


def continuous(cr,w,h,cam,track,t,path,message,interval=None):
    color(cr,BG)
    cr.paint()
    if path is None:
        text(cr,w/2,h/2,message,13)
        return []
    frame = track.frame(t)
    parts = continuous_parts(path,t,interval)
    if interval is None and not frame:
        parts = []
    empty = 'В интервале нет данных IMU' if interval else 'Нет непрерывных данных IMU'
    targets = []
    for (part,a,b),rect,number in panels(cr,w,h,parts,empty):
        continuous_part(cr,*rect[2:],cam,t,frame,part,a,b,number,interval is not None)
        targets.append(SeriesPanel(rect,(part.times[0],part.times[-1])))
    return targets


def continuous_part(cr,w,h,cam,t,frame,part,a,b,number,filtered):
    # Края окна могут оказаться внутри одного приращения. Сначала берём
    # точные границы из модели движения, затем прореживаем только середину.
    first,last = part.at(a),part.at(b)
    lo,hi = bisect_right(part.times,a),bisect_left(part.times,b)
    indices = range(lo,hi,max(1,ceil((hi-lo)/min(800,w+h))))
    times = [a]+[part.times[i] for i in indices]+[b]
    points = [first.point]+[part.point(i) for i in indices]+[last.point]
    active = a<=t<=b and frame is not None
    state = part.at(t) if active else None
    center,offset,step = path_grid(cr,w,h,cam,points,state.point if state else None)
    projected = [cam(add(offset,p)) for p in points]
    cut = bisect_right(times,t)
    passed = projected[:cut]
    ahead = projected[cut:]
    styles = [part.flags[i] for i in indices]+[last.flags]
    if state:
        passed.append(cam(center))
        ahead.insert(0,cam(center))
        styles[cut-1:] = [state.flags]
    cr.set_dash((3,4))
    line(cr,ahead,MUTED,1.8,.7)
    cr.set_dash(())
    cr.set_line_cap(1)
    line(cr,passed,BG,5,.7)
    start = 0
    for j in range(1,len(passed)):
        if j==len(passed)-1 or styles[j-1]!=styles[j]:
            flags = styles[j-1]
            stroke = GOLD if flags & fusion.WEAK else BLUE if flags & fusion.GPS else MINT
            line(cr,passed[start:j+1],stroke,2.8)
            start = j
    dot(cr,projected[0],4,INK)
    # Метка шага принадлежит фактическому узлу, а не обрезанному краю.
    begin = bisect_left(part.steps,bisect_left(part.times,a))
    end = bisect_right(part.steps,last.index)
    done = bisect_right(part.steps,bisect_right(part.times,t)-1,begin,end)
    for k in range(begin,end,max(1,ceil((end-begin)/200))):
        p = cam(add(offset,part.point(part.steps[k])))
        dot(cr,p,3.5,BG)
        dot(cr,p,2.3,INK if k<done else MUTED)
    if active and done>begin:
        dot(cr,cam(add(offset,part.point(part.steps[done-1]))),4,GOLD)
    rotation = fusion.rotate_phone(frame.rotation,state.yaw) if active else None
    length = last.length-first.length if filtered else state.length
    title = f'Путь ≈ {length:.2f} м'
    if end>begin:
        title += f' · шаги {(end if filtered else done)-begin}'
    path_marker(cr,w,h,cam,center,rotation,title,step,number)
    if not active or w<230 or h<95:
        return
    label = {fusion.REST:'Остановка',fusion.STEP:'Шаги',fusion.HAND:'Перенос',
             fusion.INERTIAL:'Оценка по IMU',fusion.HOLD:'Позиция удержана'}[state.flags & fusion.SOURCE]
    if state.flags & fusion.MAG:
        label += ' + компас'
    if state.flags & fusion.GPS:
        label += ' + GPS'
    text(cr,w-10,h-10,label,12,GOLD if state.flags & fusion.WEAK or state.flags==fusion.HOLD else INK,1)


def transfer_parts(track,interval):
    left,right = interval
    lo,hi = bisect_left(track.times,left),bisect_right(track.times,right)-1
    first = max(0,bisect_right(track.move_times,left)-1)
    last = bisect_right(track.move_times,right)
    parts = []
    # Остановки сохраняют локальный ноль. Только потеря привязки
    # начинает новую серию переносов и требует отдельной сетки.
    for start,stop,_ in track.moves[first:last]:
        if stop<lo or start>hi:
            continue
        trail = track.trails[track.segments[start]]
        if parts and parts[-1][0] is trail:
            continue
        a = bisect_left(trail.indices,lo)
        b = bisect_right(trail.indices,hi)
        if a<b:
            parts.append((trail,memoryview(trail.indices)[a:b]))
    return parts


def trajectory(cr,w,h,cam,track,t,frame,interval=None):
    color(cr,BG)
    cr.paint()
    if interval:
        parts = transfer_parts(track,interval)
    elif not frame or frame.position is None:
        message = 'Нет данных в этот момент' if not frame else 'Нет пары остановок'
        text(cr,w/2,h/2-3,message,14)
        if track.moves:
            text(cr,w/2,h/2+18,'Нажмите → для перехода к переносу',12,MUTED)
        return []
    else:
        trail = track.trails.get(frame.segment)
        parts = [(trail,trail.indices if trail else ())]
    targets = []
    for (trail,indices),rect,number in panels(cr,w,h,parts,'В интервале нет переносов'):
        active = not interval or track.times[indices[0]]<=t<=track.times[indices[-1]]
        transfer(cr,*rect[2:],cam,track,t,frame if active else None,trail,indices,number,bool(interval))
        if trail:
            targets.append(SeriesPanel(rect,(track.times[trail.indices[0]],track.times[trail.indices[-1]])))
    return targets


def transfer(cr,w,h,cam,track,t,frame,trail,indices,number,filtered):
    i = bisect_right(track.times,t)-1
    position = frame.position if frame else None
    if trail:
        # На обзоре дня десятки сеток. Ограничиваем детализацию размером каждой.
        limit = min(900,max(12,int(w*h/60)))
        samples = list(indices[::max(1,ceil(len(indices)/limit))])
        if samples[-1]!=indices[-1]:
            samples.append(indices[-1])
        points = [track.position(j) for j in samples]
    else:
        points = [position]
    center,offset,step = path_grid(cr,w,h,cam,points,position)
    if trail:
        cut = bisect_right(samples,i)
        projected = [cam(add(offset,p)) for p in points]
        current = [cam(center)] if center is not None else []
        cr.set_dash((3,4))
        line(cr,current+projected[cut:],MUTED,2,.8)
        cr.set_dash(())
        passed = projected[:cut]+current
        line(cr,passed,BG,5,.7)
        line(cr,passed,MINT,2.7)
        dot(cr,projected[0],4,INK)
        first = bisect_left(trail.stops,indices[0])
        last = bisect_right(trail.stops,min(i,indices[-1]))
        for stop in trail.stops[first:last]:
            p = cam(add(offset,track.position(stop)))
            dot(cr,p,4,BG)
            dot(cr,p,2.5,GOLD)
        length = (trail.progress(track,indices[-1])[0]-trail.progress(track,indices[0])[0]
                  if filtered else trail.progress(track,i)[0])
        title = f'Путь ≈ {length:.2f} м'
        if frame and i>=indices[0] and w>=210:
            move = track.moves[bisect_right(track.move_times,t)-1]
            if track.large_correction(move):
                text(cr,w-10,h-10,'Большая поправка',12,GOLD,1)
    else:
        title = f'Участок {frame.segment}'
    path_marker(cr,w,h,cam,center,frame.rotation if frame else None,title,step,number)


def step_end(walk,j):
    # Без курса в points есть только начало. Границу определяем по следующей серии.
    return walk.legs[j+1].first if j+1<len(walk.legs) else len(walk.times)


def step_parts(walk,interval):
    left,right = interval
    lo,hi = bisect_left(walk.times,left),bisect_right(walk.times,right)
    first = max(0,bisect_right(walk.starts,left)-1)
    last = bisect_right(walk.starts,right)
    parts = []
    for j in range(first,last):
        leg = walk.legs[j]
        # Индекс 0 оставляем для начала локальных координат.
        a = max(lo,leg.first)-leg.first+1
        b = min(hi,step_end(walk,j))-leg.first
        if a<=b:
            parts.append((leg,a,b))
    return parts


def steps_3d(cr,w,h,cam,track,t,room,interval=None):
    color(cr,BG)
    cr.paint()
    walk = track.walk
    if not walk.legs:
        text(cr,w/2,h/2,'Серии шагов не найдены',14)
        text(cr,w/2,h/2+20,'Нужны хотя бы 4 ритмичных шага',12,MUTED)
        return []
    count,current,n = walk.at(t)
    if interval:
        parts = step_parts(walk,interval)
    else:
        current = current or walk.legs[0]
        parts = [(current,0,len(current.points)-1)]
    targets = []
    for (leg,a,b),rect,number in panels(cr,w,h,parts,'В интервале нет шагов'):
        active = not interval or (interval[0]<=t<=interval[1] and leg is current
                                  and a<=n<=b and not walk.ended(t,count))
        frame = track.frame(t) if active else None
        draw_steps(cr,*rect[2:],cam,track,room,leg,a,b,count-leg.first,frame,number)
        start = walk.times[leg.first]
        end = step_end(walk,bisect_left(walk.starts,start))
        targets.append(SeriesPanel(rect,(start,walk.times[end-1])))
    return targets


def draw_steps(cr,w,h,cam,track,room,leg,a,b,n,frame,number):
    if leg.source=='unknown':
        if w<70 or h<50:
            dot(cr,(w/2,h/2),2,GOLD)
            return
        if number:
            text(cr,8,16,number,12,INK,0)
        text(cr,w/2,h/2+7,'Направление неизвестно' if w>=200 else 'Нет курса',12)
        if w>=200 and h>=90:
            text(cr,w/2,h/2+25,'Доступна только длина пути',12,MUTED)
        return
    # Высота телефона задана в настройках, а шаги лежат на полу.
    height = room.origin[2]
    def ground(i):
        x,y = leg.points[i]
        return x*room.stride,y*room.stride,0.
    indices = set(range(a,b+1,max(1,ceil((b-a+1)/500))))
    indices.add(b)
    if a<=n<=b:
        indices.add(n)
    indices = sorted(indices)
    points = [ground(i) for i in indices]
    position = (*ground(n)[:2],height) if frame else None
    # Высота сетки не меняется при уходе бегунка за границу окна.
    center,offset,step = path_grid(cr,w,h,cam,points+[(*points[0][:2],height)],position,True)
    screen = [cam(add(offset,p)) for p in points]
    cut = bisect_right(indices,n)
    cr.set_dash((4,4))
    line(cr,screen[max(0,cut-1):],MUTED,2.)
    cr.set_dash(())
    line(cr,screen[:cut],MINT,3.)
    for i,p in enumerate(screen):
        dot(cr,p,4.5,BG)
        dot(cr,p,3,INK if i<cut else MUTED)
    q = None
    if frame:
        dot(cr,screen[cut-1],5,GOLD)
        # Совмещаем локальную систему гироскопа с курсом последнего шага.
        k = max(1,n)
        i = track.steps[leg.first+k-1]
        vector,_ = direction(track.values[7*i:7*i+4],True,None)
        x,y = leg.points[k]
        ax,ay = leg.points[k-1]
        yaw = atan2(*vector)-atan2(x-ax,y-ay) if vector else 0.
        q = fusion.rotate_phone(frame.rotation,yaw)
    title = f'Шагов в интервале  {b-a+1}' if a else f'В серии {n} / {b}'
    path_marker(cr,w,h,cam,center,q,title,step,number)
    if w>=240 and h>=100:
        source = 'Компас' if leg.source=='magnetic' else 'Гироскоп'
        text(cr,w-10,h-10,f'{source} · Z модели {height:g} м',12,MUTED,1)


def route(cr,w,h,track,t,stride,zoom,pan):
    color(cr, BG)
    cr.paint()
    field = track.field_at(t)
    if field:
        frame = track.frame(t)
        reading = f'{hypot(*field):.1f} мкТл'
        if frame:
            vector,source = direction(frame.rotation,False,field)
            if source == 'magnetic':
                bearing = round(degrees(atan2(*vector)))%360
                reading = f'≈{bearing}° · '+reading
        text(cr,w-12,19,reading,11,BLUE,1)
    count,leg,n = track.walk.at(t)
    if not track.walk.legs:
        text(cr,w/2,h/2,'Серии шагов не найдены',14)
        text(cr,w/2,h/2+20,'Нужны хотя бы 4 ритмичных шага',12,MUTED)
        return
    leg = leg or track.walk.legs[0]
    if leg.source == 'unknown':
        text(cr,w/2,h/2,'Направление неизвестно',14)
        text(cr,w/2,h/2+20,'Доступна только длина пути',12,MUTED)
        return
    title = '↑ Магнитный север' if leg.source=='magnetic' else '↑ Первый шаг · гироскоп'
    text(cr,12,19,title,12,MUTED,0)
    xs,ys = zip(*leg.points)
    # Вписываем весь участок сразу, чтобы масштаб не прыгал на каждом шаге.
    k = zoom*min((w-48)/max(2,max(xs)-min(xs)),(h-78)/max(2,max(ys)-min(ys)))
    cx = w/2+pan[0]-(min(xs)+max(xs))*k/2
    cy = h/2+pan[1]+(min(ys)+max(ys))*k/2
    scale = stride/k
    grid = grid_step(15*scale,.1)
    pitch = grid/scale
    cr.save()
    cr.rectangle(0,26,w,h-52)
    cr.clip()
    for i in range(ceil(w/pitch)):
        x = cx%pitch + i*pitch
        line(cr,[(x,0),(x,h)],MUTED,.8,.17)
    for i in range(ceil(h/pitch)):
        y = cy%pitch + i*pitch
        line(cr,[(0,y),(w,y)],MUTED,.8,.17)
    points = [(cx+x*k,cy-y*k) for x,y in leg.points]
    cr.set_line_cap(1)
    cr.set_line_join(1)
    line(cr,points[n:],MUTED,2.5,.55)
    if n:
        line(cr,points[:n+1],MINT,3.5)
        if k >= 10:
            for p in points[1:n]:
                dot(cr,p,2.5,INK)
    dot(cr,points[0],5,BG)
    dot(cr,points[0],3.5,INK)
    if n and not track.walk.ended(t,count):
        dot(cr,points[n],11,GOLD,.2)
        dot(cr,points[n],6,GOLD)
    cr.restore()
    text(cr,12,h-8,f'Сетка {grid:g} м',11,MUTED,0)
    x,y = leg.points[n]
    text(cr,w-12,h-8,f'X {x*stride:+.1f}   Y {y*stride:+.1f} м',12,MINT,1)
