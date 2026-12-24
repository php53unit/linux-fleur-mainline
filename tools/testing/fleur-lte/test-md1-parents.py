#!/usr/bin/env python3
"""Проверка чтения PLL без обращения к аппаратуре."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[3]
src = (root / "drivers/clk/mediatek/clk-fleur-md1.c").read_text()
body = src[src.index("struct fleur_pll {"):src.index("static struct fleur_pll plls[]")]
prefix = r"""
#include <assert.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <errno.h>
typedef uint32_t u32;
typedef uint64_t u64;
#define __iomem
#define BIT(n) (1u << (n))
#define GENMASK(h,l) (((~0u) >> (31-(h))) & (~0u << (l)))
#define DIV_ROUND_UP_ULL(n,d) (((n)+(d)-1)/(d))
#define container_of(p,t,m) ((t *)((char *)(p)-offsetof(t,m)))
struct clk_hw { int dummy; };
struct clk_ops {
 int (*enable)(struct clk_hw *);
 int (*is_enabled)(struct clk_hw *);
 unsigned long (*recalc_rate)(struct clk_hw *, unsigned long);
};
static u32 readl(void *p) { return *(u32 *)p; }
"""
suffix = r"""
int main(void)
{
 u32 regs[4] = {0};
 struct fleur_pll pll = { .base = regs, .con = 0, .pwr = 12 };
 assert(!fleur_pll_ops.is_enabled(&pll.hw));
 assert(fleur_pll_enable(&pll.hw) == -EIO);
 regs[0] = 1; regs[3] = 1;
 assert(fleur_pll_enable(&pll.hw) == 0);
 regs[3] = 3;
 assert(!fleur_pll_ops.is_enabled(&pll.hw));
 regs[1] = 8u << 14;
 assert(fleur_pll_rate(&pll.hw, 26000000) == 208000000);
 regs[1] |= 2u << 24;
 assert(fleur_pll_rate(&pll.hw, 26000000) == 52000000);
 puts("Модель родительских PLL пройдена");
 return 0;
}
"""
with tempfile.TemporaryDirectory() as tmp:
    p = Path(tmp)
    (p / "test.c").write_text(prefix + body + suffix)
    subprocess.run(["cc", "-Wall", "-Werror", str(p / "test.c"), "-o", str(p / "test")], check=True)
    subprocess.run([str(p / "test")], check=True)
