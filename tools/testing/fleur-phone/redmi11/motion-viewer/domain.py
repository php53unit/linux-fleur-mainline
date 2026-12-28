"""Оси комнаты правые, Z вверх. Кватернион переводит оси телефона в комнату."""
from math import asin, cos, hypot, radians, sin, sqrt

G = 9.80665
MAX_GAP = 0.20
GPS_TIMEOUT = 2.5
ZERO = (0., 0., 0.)


def mul(v, k):
    return v[0]*k, v[1]*k, v[2]*k


def add(a, b):
    return a[0]+b[0], a[1]+b[1], a[2]+b[2]


def unit(v):
    n = hypot(*v)
    return tuple(x/n for x in v)


def rotate(q, v):
    w, x, y, z = q
    a, b, c = v
    u, j, k = 2*(y*c-z*b), 2*(z*a-x*c), 2*(x*b-y*a)
    return (a+w*u+y*k-z*j, b+w*j+z*u-x*k, c+w*k+x*j-y*u)


def level(acc):
    x, y, z = acc
    n = hypot(x, y, z)
    if n < 0.01:
        return None
    if n+z < 1e-8:
        return (0., 1., 0., 0.)
    return unit((n+z, y, -x, 0.))


def attitude(q, dt, acc, gyro):
    if q is None or not 0 < dt <= MAX_GAP or gyro is None:
        return level(acc)
    w, x, y, z = q
    u, v, r = gyro
    if hypot(u, v, r) < .006:
        u = v = r = 0.
    # При сильном разгоне направление показания акселерометра не задаёт вертикаль.
    n = hypot(*acc)
    if abs(n-G) < .8:
        a, b, c = acc
        i, j, k = 2*(x*z-w*y), 2*(y*z+w*x), 1-2*(x*x+y*y)
        gain = (.85 if hypot(u, v, r) < .06 else .32) / n
        u += gain*(b*k-c*j)
        v += gain*(c*i-a*k)
        r += gain*(a*j-b*i)
    h = dt/2
    return unit((w-h*(x*u+y*v+z*r), x+h*(w*u+y*r-z*v),
                 y+h*(w*v+z*u-x*r), z+h*(w*r+x*v-y*u)))


def forces(acc_world, mass_g):
    mass = mass_g / 1000
    gravity = (0., 0., -G*mass)
    support = mul(acc_world, mass)
    return gravity, support, add(gravity, support)


def corrected_motion(samples, drift=ZERO):
    """Путь от покоя до покоя и модуль поправки конечной точки в метрах."""
    speed = position = ZERO
    t0, previous = samples[0]
    last = t0
    path = []
    for t, acc in samples[1:]:
        dt = t-last
        next_speed = add(speed, mul(add(previous, acc), dt/2))
        position = add(position, mul(add(speed, next_speed), dt/2))
        path.append((t-t0, position))
        last, previous, speed = t, acc, next_speed
    # Средняя ошибка ускорения задаётся остатком скорости, её изменение —
    # разницей показаний на двух остановках. Интеграл поправки скорости
    # сохраняет стартовую точку и обнуляет скорость в конце переноса.
    duration = last-t0
    correction = ZERO
    for i,(elapsed,point) in enumerate(path):
        fraction = elapsed/duration
        correction = add(mul(speed,elapsed*fraction/2),
                         mul(drift,elapsed**2*(fraction/6-.25)))
        path[i] = add(point,mul(correction,-1))
    return path,hypot(*correction)


def displacement(samples):
    """Смещения при постоянной ошибке ускорения."""
    yield from corrected_motion(samples)[0]


def distance(a, b):
    """Расстояние по сфере в метрах, в том числе через 180-й меридиан."""
    lat1, lon1 = map(radians, a)
    lat2, lon2 = map(radians, b)
    h = sin((lat1-lat2)/2)**2 + cos(lat1)*cos(lat2)*sin((lon1-lon2)/2)**2
    return 12_742_000*asin(sqrt(min(1., h)))
