#!/usr/bin/env python3
"""Проверка последовательности MD1 на модели регистров без оборудования."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[3]
source = (root / "drivers/pmdomain/mediatek/mtk-pm-domains.c").read_text()
functions = source[source.index("static int scpsys_mt6781_md1_protect("):
                   source.index("static int scpsys_power_on(")]
prefix = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
typedef unsigned int u32;
#define BIT(n) (1U << (n))
#define PWR_RST_B_BIT BIT(0)
#define PWR_ON_BIT BIT(2)
#define MTK_POLL_DELAY_US 10
#define MTK_POLL_TIMEOUT 1000000
struct regmap { unsigned int regs[256]; int calls, fail_at; bool infra, stuck; };
struct scpsys { struct regmap *base; };
struct scpsys_domain { struct scpsys *scpsys; struct regmap *infracfg; };
static int fault(struct regmap *r) { return ++r->calls == r->fail_at; }
static int regmap_read(struct regmap *r, unsigned int off, unsigned int *v)
{
    if (fault(r)) return -EIO;
    *v = r->regs[off / 4];
    return 0;
}
static int regmap_write(struct regmap *r, unsigned int off, unsigned int v)
{
    if (fault(r)) return -EIO;
    if (r->infra) {
        unsigned int sta = off == 0x2a0 || off == 0x2a4 ? 0x228 : 0x258;
        if (off == 0x2a0 || off == 0x2a8) r->regs[sta / 4] |= v;
        else if (off == 0x2a4 || off == 0x2ac) r->regs[sta / 4] &= ~v;
        else assert(0);
    } else {
        r->regs[off / 4] = v;
        if (off == 0x300 && !r->stuck)
            r->regs[0x16c / 4] = (v & PWR_ON_BIT) ? 1 : 0;
    }
    return 0;
}
static int regmap_set_bits(struct regmap *r, unsigned int off, unsigned int bits)
{ return regmap_write(r, off, r->regs[off / 4] | bits); }
static int regmap_clear_bits(struct regmap *r, unsigned int off, unsigned int bits)
{ return regmap_write(r, off, r->regs[off / 4] & ~bits); }
#define regmap_read_poll_timeout(r, off, v, cond, delay, timeout) \
    ({ int e = regmap_read(r, off, &(v)); e ? e : ((cond) ? 0 : -ETIMEDOUT); })
"""
suffix = r"""
int main(void)
{
    struct regmap spm = {0}, infra = {.infra = true};
    struct scpsys sys = {&spm};
    struct scpsys_domain pd = {&sys, &infra};
    spm.regs[0x398 / 4] = 0xa3;
    infra.regs[0x228 / 4] = BIT(7) | BIT(3) | BIT(4) | BIT(20);
    infra.regs[0x258 / 4] = BIT(6) | BIT(21);
    assert(scpsys_mt6781_md1_on(&pd) == 0);
    assert(spm.regs[0x16c / 4] == 1);
    assert(spm.regs[0x398 / 4] == 0xa0);
    assert(infra.regs[0x228 / 4] == BIT(20));
    assert(infra.regs[0x258 / 4] == BIT(21));
    assert(scpsys_mt6781_md1_off(&pd) == 0);
    assert(spm.regs[0x16c / 4] == 0);
    assert(spm.regs[0x398 / 4] == 0xa3);
    assert(!(spm.regs[0x300 / 4] & PWR_RST_B_BIT));
    assert(infra.regs[0x228 / 4] == (BIT(7) | BIT(3) | BIT(4) | BIT(20)));
    assert(infra.regs[0x258 / 4] == (BIT(6) | BIT(21)));
    memset(&spm, 0, sizeof(spm));
    spm.stuck = true;
    assert(scpsys_mt6781_md1_on(&pd) == -ETIMEDOUT);
    memset(&spm, 0, sizeof(spm));
    spm.fail_at = 1;
    assert(scpsys_mt6781_md1_on(&pd) == -EIO);
    spm.fail_at = spm.calls + 1;
    assert(scpsys_mt6781_md1_off(&pd) == -EIO);
    puts("Модель MD1: включение, выключение, сохранение соседних битов и ошибки пройдены");
}
"""
with tempfile.TemporaryDirectory() as tmp:
    c = Path(tmp) / "test.c"
    exe = Path(tmp) / "test"
    c.write_text(prefix + functions + suffix)
    subprocess.run(["cc", "-std=gnu11", "-Wall", "-Werror", str(c), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
