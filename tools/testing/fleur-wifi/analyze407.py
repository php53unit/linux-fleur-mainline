"""Воспроизведение нулевого профиля из отчёта MIEL407 на ПК, без SMC."""
from pathlib import Path
import subprocess
import sys
import tempfile

from lk355 import require
from receive345 import valid

frame = Path(sys.argv[1]).read_bytes().strip()
require(valid(frame) and frame.startswith(b"MIEL407 slot=B "), "frame")
for key in (b"emi=snapshot", b"control31=match", b"r27=zero:unknown", b"r18=zero:unknown",
            b"apc27=00000000:00000000", b"apc18=00000000:00000000", b"wmt=5:6",
            b"step=conn405", b"owner=emi27:-13:0", b"load=blocked:emi27", b"scan=skipped"):
    require(frame.split().count(key) == 1, key.decode())

# Сохраняем сравнения и порядок чтения из аппаратной реализации.
# Подменяем только источник данных и перебираем каждую допустимую базу.
code = Path(__file__).with_name("emi407.inc").read_text(encoding="utf-8")
profile = code[code.index("static int profile407("):code.index("\n#endif", code.index("static int profile407("))]
source = r"""
#include <stdint.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
typedef uint32_t u32;
#define SZ_1G 0x40000000ULL
#define SMCCC_CONDUIT_SMC 1
#define arm_smccc_1_1_get_conduit() SMCCC_CONDUIT_SMC
struct reserved_mem { uint64_t base, size; };
struct arm_smccc_res { unsigned long a0; };
static u32 region, reads, words[4];
static void read407(u32 command, u32 off, struct arm_smccc_res *res)
{
    u32 field = (off >> 8) - 1;
    u32 id = (off & 255) / 4;
    if (command != 0xc2000261 || (off & 3) || field > 3 ||
        (id != region && id != 31)) abort();
    reads++;
    res->a0 = id == 31 ? (field == 1 ? 0x3ffff : 0) : words[field];
}
#define arm_smccc_smc(op,off,b,c,d,e,f,g,res) read407(op,off,res)
""" + profile + r"""
int main(void)
{
    unsigned int n = 0;
    for (region = 27; region >= 18; region -= 9) {
        struct reserved_mem pool = {.size = (region == 27 ? 5 : 6) << 20};
        for (pool.base = SZ_1G; pool.base + pool.size <= 3 * SZ_1G; pool.base += 1U << 24) {
            reads = 0;
            words[0] = words[1] = words[2] = words[3] = 0;
            if (profile407(region, &pool) != -EACCES) return 1;
            if (reads != (pool.base == SZ_1G ? 4 : 2)) return 2;
            /* Положительный контроль сравнения, без вывода о блокировке. */
            words[0] = (pool.base - SZ_1G) >> 16;
            words[1] = words[0] + (pool.size >> 16) - 1;
            words[2] = 0xb6da28;
            words[3] = 0xb6db6d;
            reads = 0;
            if (profile407(region, &pool) || reads != 16) return 3;
            n++;
        }
    }
    printf("V407_PROFILE_REPLAY pools=%u zero=-13 exact=0 lock=unknown writes=0\n", n);
    return n != 256;
}
"""
with tempfile.TemporaryDirectory() as tmp:
    binary = Path(tmp) / "replay"
    subprocess.run(["cc", "-x", "c", "-Wall", "-Wextra", "-Werror", "-", "-o", binary],
                   text=True, input=source, check=True)
    subprocess.run([binary], check=True)
