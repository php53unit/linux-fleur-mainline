"""Проверка локальной копии LK и геометрии boot v2. Без транспорта Fastboot."""
import gzip
from hashlib import sha256
from pathlib import Path
from struct import unpack_from
import sys

from boot352 import align, unpack
from ready352 import PIN


def require(condition, field):
    if not condition:
        raise ValueError(field)


def inspect_lk(data):
    require(sha256(data).hexdigest() == "8b47be586ce3711e4082a54970674b65cda748690ca72d67fe0b9868c35d8dcc",
            "Неизвестная сборка LK")

    def word(offset):
        return unpack_from("<I", data, offset)[0]

    # Смещения файла с заголовком MTK. PC у ADD в Thumb указывает на адрес +4.
    require(word(0x34) == 512 and word(0x274) == 0x4c400000, "LK layout")
    require(data[0x2a86a:0x2a86e].hex() == "dff8b079" and data[0x2a87a:0x2a87c].hex() == "7f44", "r7")
    table = 0x2a87a + 4 + word(0x2b21c)
    require(data[0x2ae48:0x2ae5c].hex() == "dff8bc150122dff8bc05134679587844fef7eefe", "boot registration")
    name = 0x2ae56 + 4 + word(0x2b40c)
    require(data[name:name + 5] == b"boot\0", "boot name")
    handler = (word(table + word(0x2b408)) & ~1) - word(0x274) + 512
    require(handler == 0x2c654 and data[handler:handler + 12].hex() == "2de9f04f40f27c609db00f46",
            "cmd_boot")
    require(data[0x2c6d2:0x2c6f8].hex() ==
            "606a84f83f6248b3d4f808a0451e2269ee4305eb0a08ab1806ea080833404344184448454dd8",
            "kernel + ramdisk")
    require(data[0x2c866:0x2c874].hex() == "616a226960694144394412f04cea", "ramdisk copy")
    print("V355_LK boot=registered handler=0x2c654 runtime=unknown")


def layout(image):
    kernel, ram, dtb = unpack(image)
    page = unpack_from("<I", image, 36)[0]
    minimum = page + align(len(kernel), page) + align(len(ram), page)
    require(minimum < len(image) and image[minimum:minimum + len(dtb)] == dtb and dtb, "DTB")
    # Дополнительно учитываем размер ядра после распаковки.
    spans = [(unpack_from("<I", image, field)[0], size) for field, size in
             ((12, len(gzip.decompress(kernel))), (20, len(ram)), (32, len(dtb)))]
    require(unpack_from("<Q", image, 1652)[0] == spans[2][0], "tags/DTB")
    for (start, size), (limit, _) in zip(spans, spans[1:] + [(0x4c400000, 0)]):
        require(0x40000000 <= start < start + size <= limit, "RAM overlap")
    require(b"androidboot.slot_suffix=" not in image[64:576] + image[608:1632], "slot override")
    return minimum


if __name__ == "__main__":
    lk, blob = (Path(arg).read_bytes() for arg in sys.argv[1:])
    inspect_lk(lk)
    require(sha256(blob).hexdigest() == PIN, "v351")
    minimum = layout(blob)
    try:
        layout(blob[:minimum])
    except ValueError:
        pass
    else:
        raise RuntimeError("Принят образ без DTB")
    print(f"V355_LAYOUT bytes={len(blob)} minimum={minimum} dtb_required=1 slot=external")
