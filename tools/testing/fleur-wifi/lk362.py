"""Сопоставление источников режима и выхода при пустом boot в архивном LK."""
from lk357 import calls, check, lk, require, u32

got = 0x375e + u32(0x38c4)
require(got == 0x294e6 + u32(0x297b0), "GOT")
mode = u32(got + u32(0x297f0))
require(mode == u32(got + u32(0x38d0)), "boot mode")
require(calls[0x2dbe] == 0x3754, "mode selection")
check(0x3754, "f8b55b4c5b4b7c44")
check(0x3776, "1af0bffb002878d1")
check(0x1def8, "00b583b0002302a940f2b45041f8043dfef7cafabdf80400c0f34030")
check(0x3870, "214878443af0ecfa154b63222846e3581a60")
require(lk.startswith(b"[FASTBOOT] reboot to boot loader", 0x3876 + u32(0x38f8)), "reboot")
check(0x3844, "2948294678443af001fb204b6322e3581a60f8bd")
require(lk.startswith(b"%s Enable factory mode", 0x384c + u32(0x38ec)), "factory")
check(0x30790, "2d4b63222d482e497b441b6878441a60")
require(u32(0x3079c + u32(0x30848)) == mode, "dump mode")
# Такая же константа в меню сама по себе не означает запись режима.
check(0x2b7ee, "9e4b04467b440593")
check(0x2ba02, "2a4b63220599cc582260")
require(0x2b7f6 + u32(0x2ba68) == got and u32(got + u32(0x2baac)) != mode, "menu")

# Обе ветви NULL, с печатью сообщения и без неё, сходятся в panic.
check(0x4f9e0, "002c00f06581")
check(0x4fcb0, "d3f75cfe0028c2d059487844eef7c8f8bde7")
check(0x4fc3e, "754938467944eef7aef9")
require(calls[0x4fc44] == 0x3dfa4, "fatal")
check(0x3dfa4, "0eb4014600b582b003ac084854f8045b7844fff74bff0620faf7faf9214628460194fff7cbfffff725ff")
require(lk.startswith(b"panic (caller %p): ", 0x3dfb8 + u32(0x3dfd0)), "panic")
check(0x3de18, "064a08b57a44126813680133012b136001d0c5f781fce5f718e9fae7")
print("V362_LK reboot=99 exclusive=no null_boot=panic")
