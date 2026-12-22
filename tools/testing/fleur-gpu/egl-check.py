#!/usr/bin/env python3
"""Проверить рендерер EGL и чтение пикселя через OpenGL ES."""
import ctypes as c
import os

os.environ["EGL_PLATFORM"] = "surfaceless"
egl = c.CDLL("libEGL.so.1")
gl = c.CDLL("libGLESv2.so.2")
ptr, integer = c.c_void_p, c.c_int


def bind(lib, name, result, *args):
    fn = getattr(lib, name)
    fn.restype, fn.argtypes = result, args
    return fn


get_display = bind(egl, "eglGetDisplay", ptr, ptr)
initialize = bind(egl, "eglInitialize", integer, ptr, ptr, ptr)
choose = bind(egl, "eglChooseConfig", integer, ptr, c.POINTER(integer),
              c.POINTER(ptr), integer, c.POINTER(integer))
bind_api = bind(egl, "eglBindAPI", integer, c.c_uint)
surface = bind(egl, "eglCreatePbufferSurface", ptr, ptr, ptr, c.POINTER(integer))
context = bind(egl, "eglCreateContext", ptr, ptr, ptr, ptr, c.POINTER(integer))
current = bind(egl, "eglMakeCurrent", integer, ptr, ptr, ptr, ptr)
get_string = bind(gl, "glGetString", c.c_char_p, c.c_uint)
clear_color = bind(gl, "glClearColor", None, c.c_float, c.c_float, c.c_float, c.c_float)
clear = bind(gl, "glClear", None, c.c_uint)
read = bind(gl, "glReadPixels", None, integer, integer, integer, integer,
            c.c_uint, c.c_uint, ptr)

display = get_display(None)
if not display or not initialize(display, None, None) or not bind_api(0x30A0):
    raise SystemExit("Не удалось запустить EGL")
attrs = (integer * 7)(0x3033, 1, 0x3040, 4, 0x3024, 8, 0x3038)
config, count = ptr(), integer()
if not choose(display, attrs, c.byref(config), 1, c.byref(count)) or not count.value:
    raise SystemExit("Нет конфигурации EGL")
size = (integer * 5)(0x3057, 1, 0x3056, 1, 0x3038)
version = (integer * 3)(0x3098, 2, 0x3038)
surf = surface(display, config, size)
ctx = context(display, config, None, version)
if not surf or not ctx or not current(display, surf, surf, ctx):
    raise SystemExit("Не удалось создать контекст OpenGL ES")
renderer = (get_string(0x1F01) or b"").decode()
print("Рендерер:", renderer)
clear_color(1, 0, 0, 1)
clear(0x4000)
pixel = (c.c_ubyte * 4)()
read(0, 0, 1, 1, 0x1908, 0x1401, pixel)
if pixel[0] < 250 or pixel[1] > 5 or pixel[2] > 5:
    raise SystemExit("Проверка пикселя не пройдена")
print("Проверка пикселя пройдена")
if not any(name in renderer.lower() for name in ("panfrost", "mali")):
    raise SystemExit("Аппаратный рендерер Mali не обнаружен")
