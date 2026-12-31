"""Выбор страниц из пула Xiaomi и вычисление двух адресов."""
import hashlib
import sys
from pathlib import Path

root = Path(sys.argv[1]).parent / "xiaomi"


def lines(path, digest):
    data = (root / path).read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise SystemExit(path)
    return data.decode().splitlines()


bitmap = lines("lib/bitmap.c", "5da36159902c973723b3d873242ec89f73b1eee1d3e7a67e634d4824043f9d67")
dma = lines("drivers/base/dma-coherent.c", "13733fbcdebc3bbb74fa241148a894b7d6a299d1fce58154a3baedecc6f19017")
# Изолируем имена от функций гостевого ядра. Буферы представлены числами.
body = "\n".join(bitmap[984:1041] + bitmap[1056:1068])
print(body.replace("int bitmap_find_free_region", "static int find140")
      .replace("__reg_op", "region140").replace("REG_OP_", "OP140_")
      .replace("min(nbits_reg,  BITS_PER_LONG)", "min_t(int, nbits_reg, BITS_PER_LONG)"))
print("static bool alloc140(struct pool140 *mem, u32 size, u64 *dma_handle, u64 *cpu) {")
print("int order = get_order(size), pageno; u64 ret;")
print("\n".join(dma[172:184]).replace("bitmap_find_free_region", "find140"))
print("*cpu = ret; return true; err: return false; }")
