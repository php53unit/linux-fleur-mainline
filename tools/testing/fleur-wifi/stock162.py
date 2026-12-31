"""Регистрация LastBus и условия доступа к общему дампу в Image Xiaomi."""
from stock129 import kernel
from stock160 import check

check(0x6dfb6c, 0xb000d088, 0xf9071d00)
check(0x1711e20, 0xf0004ee8, 0xf9471d08, 0xb40000e8, 0xd0003420,
      0x912fe000, 0xaa1f03e1, 0x97bb19ff)
check(0x1711e50, 0x12800000)
if b"mediatek,lastbus-v1\0" not in kernel:
    raise SystemExit("V162_COMPAT")
for name in (b"lastbus_dump", b"lastbus_timeout", b"infra_event", b"peri_event"):
    if name + b"\0" in kernel:
        raise SystemExit("V162_REVIEW_SYSFS " + name.decode())

# Проверяем и ветвь с собственным init, и путь с двумя of_iomap.
check(0x6dfb90, 0xf9406d09, 0xb40000a9, 0xaa0803e0, 0xd63f0120,
      0x2a1f03e0, 0x14000017)
check(0x6dfbb0, 0x2a1f03e1, 0x9414d5cb, 0xf9471e88, 0xf9005500,
      0xb4000120, 0xf9412e60, 0x52800021, 0x9414d5c5, 0xf9471e88,
      0xf9005100, 0xb40000c0, 0x2a1f03e0, 0x14000008)
check(0x6dfbfc, 0x12800160, 0xa9414ff4, 0xa8c27bfd, 0xd65f03c0)
check(0x6e0294, 0xf9405109, 0xb4000329, 0xf9405509, 0xb40002e9)
print("V162_PROBE infra=0 peri=1 map_error=-12 sysfs_names=0 dump_requires=both")
