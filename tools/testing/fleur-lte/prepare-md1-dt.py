#!/usr/bin/env python3
"""Добавить отключённую привязку MD1 к проверенному DTB Miel."""
import argparse
import ctypes
from pathlib import Path
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("base", type=Path)
p.add_argument("output", type=Path)
p.add_argument("--overlay-out", type=Path)
p.add_argument("--dtc", required=True)
p.add_argument("--fdtoverlay", required=True)
a = p.parse_args()
lib = ctypes.CDLL("libfdt.so.1")
lib.fdt_path_offset.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
lib.fdt_get_phandle.argtypes = [ctypes.c_void_p, ctypes.c_int]
lib.fdt_get_phandle.restype = ctypes.c_uint32
lib.fdt_getprop.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_char_p,
                           ctypes.POINTER(ctypes.c_int)]
lib.fdt_getprop.restype = ctypes.c_void_p
data = ctypes.create_string_buffer(a.base.read_bytes())

def node(path):
    result = lib.fdt_path_offset(data, path.encode())
    if result < 0:
        raise ValueError(f"Нет узла {path}")
    return result

def prop(n, name):
    size = ctypes.c_int()
    ptr = lib.fdt_getprop(data, n, name.encode(), ctypes.byref(size))
    if not ptr or size.value < 0:
        raise ValueError(f"Нет свойства {name}")
    return ctypes.string_at(ptr, size.value)

root = node("/")
if b"xiaomi,miel" not in prop(root, "compatible").split(b"\0"):
    raise ValueError("Ожидался DTB Miel")
controller_path = "/syscon@10006000/power-controller"
controller = node(controller_path)
infra = node("/infracfg_ao@10001000")
md = node("/mddriver")
if prop(controller, "compatible").split(b"\0")[0] != b"mediatek,mt6781-power-controller":
    raise ValueError("Неизвестный контроллер питания")
if prop(md, "status") != b"disabled\0":
    raise ValueError("Узел MD1 должен быть отключён")
if lib.fdt_path_offset(data, (controller_path + "/power-domain@1").encode()) >= 0:
    raise ValueError("Домен MD1 уже существует")
if (prop(controller, "#power-domain-cells") != (1).to_bytes(4, "big") or
        prop(controller, "#address-cells") != (1).to_bytes(4, "big") or
        prop(controller, "#size-cells") != bytes(4)):
    raise ValueError("Неожиданный формат домена")
if b"mediatek,mddriver" not in prop(md, "compatible").split(b"\0"):
    raise ValueError("Неизвестный узел модема")
infra_handle = lib.fdt_get_phandle(data, infra)
controller_handle = lib.fdt_get_phandle(data, controller)
if not infra_handle or not controller_handle:
    raise ValueError("Нет phandle")
overlay = f"""/dts-v1/;
/plugin/;
/ {{
    fragment@0 {{
        target-path = "{controller_path}";
        __overlay__ {{
            #address-cells = <1>;
            #size-cells = <0>;
            power-domain@1 {{
                reg = <1>;
                #power-domain-cells = <0>;
                mediatek,infracfg = <0x{infra_handle:x}>;
            }};
        }};
    }};
    fragment@1 {{
        target-path = "/mddriver";
        __overlay__ {{
            mediatek,md1-power-domain = <0x{controller_handle:x} 1>;
        }};
    }};
}};
"""
with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    (d / "md1.dts").write_text(overlay)
    subprocess.run([a.dtc, "-@", "-I", "dts", "-O", "dtb", "-o",
                    str(d / "md1.dtbo"), str(d / "md1.dts")], check=True)
    if a.overlay_out:
        a.overlay_out.write_bytes((d / "md1.dtbo").read_bytes())
    subprocess.run([a.fdtoverlay, "-i", str(a.base), "-o", str(a.output),
                    str(d / "md1.dtbo")], check=True)
