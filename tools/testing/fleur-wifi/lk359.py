"""Сверка развилок download по архиву LK из v355. Только статический анализ."""
from pathlib import Path
from struct import unpack_from
import sys

from lk355 import inspect_lk, require

lk = Path(sys.argv[1]).read_bytes()
inspect_lk(lk)


def word(offset):
    return unpack_from("<I", lk, offset)[0]


def ptr(offset):
    return word(offset) - word(0x274) + 512


def check(at, code):
    require(lk.startswith(bytes.fromhex(code), at), hex(at))


check(0x3b010, "134b10b5044682b07b441b681b6823b1104b7b441b681b6853b92046fef7")
check(0x3b02e, "ecfa08b102b010bd02b0bde81040fff738bd")
check(0x3b040, "09488de8060078440068fff7abfc9de806000028e9d12046fff7b4fee8e7")
# Переменная длины имени и строка назначения отделены от записи boot.
length = word(0x3b026 + word(0x3b064))
name = word(0x3b04a + word(0x3b068))
require(length == word(0x3ac56 + word(0x3ace4)), "name length")
require(name == word(0x3ac44 + word(0x3ace0)) == word(0x3ae9e + word(0x3afe0)), "name")
check(0x3ac52, "7d442d68314628601f22204604f017fa28680023e377")
check(0x3a9bc, "60682946202204f099fb002862d0")
check(0x3aa7e, "206c2946202204f038fbb0fa80f0400938bd012038bd")
check(0x3e4c0, "a0f14103192b98bf20307047")
names = ptr(0x3a9b2 + word(0x3aa94))
records = 0x5069c + word(0x506d4)
listed = [lk[ptr(names + i * 4):ptr(names + i * 4) + 32].split(b"\0")[0].lower() for i in range(17)]
require(b"recovery" in listed and b"vendor_boot" not in listed, "name list")
require(names != records and ptr(names + 4) == ptr(records), "boot name")
require(lk.startswith(b"boot\0", ptr(names + 4)), "boot")
require(len({name, length, word(0x274) + records - 512 + 12}) == 3, "distinct fields")
# На ветке отказа меняется опубликованное значение max-download-size.
check(0x3aada, "eff71ff92060")
check(0x3aacc, "eff712b9")
require(lk.startswith(b"max-download-size\0", 0x3aadc + word(0x3aaf4)), "variable")
# Путь с рабочими буферами хранилища не рассматривается как RAM-загрузка.
check(0x3af12, "364b3a4629467b441b6818602046f4f78afe")
check(0x2fc7c, "79440968c5f800e07844c5e90289cdf800c0f5f73ff9")
require(lk.startswith(b"write_storage_proc\0", 0x2fc88 + word(0x2fcec)), "worker")
check(0x2f740, "f8b504460bf092fc0246002502f5001302f5805703f58056")
check(0x3b06c, "024b7b441b6818687047")
require(word(0x3b072 + word(0x3b078)) == word(0x2a294 + word(0x2a400)), "buffer")
print("V359_LK boot_name=shared records=distinct binding=unproven")
