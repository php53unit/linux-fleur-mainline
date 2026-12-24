#!/usr/bin/env python3
"""Проверка PWRAP-транзакций на модели MT6358/MT6366."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[3]
src = (root / "tools/testing/fleur-lte/md1-rail411.h").read_text()
body = src[src.index("int miel_pwrap_md1_rail411_snapshot("):src.rindex("#endif")]
prefix = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <errno.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef int ktime_t;
struct miel_md1_rail411 { u16 vmodem_set, vmodem_actual, vsram_others, vsram_core; };
#define MT6358_BUCK_VMODEM_ELR0 0x15a6
#define MT6358_BUCK_VMODEM_DBG0 0x159e
#define MT6358_LDO_VSRAM_CON2 0x1bf2
#define MT6358_LDO_VSRAM_CON5 0x1bf8
#define ARRAY_SIZE(x) (sizeof(x)/sizeof((x)[0]))
#define BIT(n) (1u << (n))
#define EXPORT_SYMBOL_GPL(x)
#define guard(x) mock_guard
#define WACS2_CMD 0
static int wacs_lock, wacs_uncertain, timeout, writes;
static u16 regs[0x2000 / 2];
static void mock_guard(void *p) { (void)p; }
static void usleep_range(int a, int b) { (void)a; (void)b; }
static int check_pmic_locked(void) { return 0; }
static int wacs_ready(void) { return wacs_uncertain ? -EUCLEAN : 0; }
static int wacs_fetch(u16 reg, u32 *v) { *v = regs[reg / 2]; return 0; }
static ktime_t ktime_get(void) { return 0; }
static ktime_t ktime_add_us(ktime_t t, int us) { return t + us; }
static void wrap_write(u32 v, int off)
{
 u16 reg = ((v >> 16) & 0x7fff) << 1;
 (void)off;
 regs[reg / 2] = v; writes++;
 if (reg == MT6358_BUCK_VMODEM_ELR0)
  regs[MT6358_BUCK_VMODEM_DBG0 / 2] = v & 0x7f;
}
static int wacs_wait_fresh(int want, u32 *word, ktime_t end)
{
 (void)want; (void)word; (void)end;
 return timeout ? -ETIMEDOUT : 0;
}
"""
suffix = r"""
int main(void)
{
 struct miel_md1_rail411 s;
 regs[MT6358_BUCK_VMODEM_ELR0 / 2] = 0x1234;
 regs[MT6358_BUCK_VMODEM_DBG0 / 2] = 0x34;
 regs[MT6358_LDO_VSRAM_CON2 / 2] = 0x1030;
 regs[MT6358_LDO_VSRAM_CON5 / 2] = 0x2040;
 assert(!miel_pwrap_md1_rail411_snapshot(&s));
 assert(s.vmodem_set == 0x34 && s.vmodem_actual == 0x34);
 assert(miel_pwrap_md1_rail411_prepare(false, 0x33, 0x35, 0x30) == -EAGAIN);
 assert(!writes);
 assert(!miel_pwrap_md1_rail411_prepare(false, 0x34, 0x35, 0x30));
 assert(regs[MT6358_LDO_VSRAM_CON2 / 2] == 0x104f);
 assert(regs[MT6358_BUCK_VMODEM_ELR0 / 2] == 0x1235);
 assert(regs[MT6358_LDO_VSRAM_CON5 / 2] == 0x2040);
 assert(!miel_pwrap_md1_rail411_restore());
 assert(regs[MT6358_LDO_VSRAM_CON2 / 2] == 0x1030);
 assert(regs[MT6358_BUCK_VMODEM_ELR0 / 2] == 0x1234);
 assert(!miel_pwrap_md1_rail411_prepare(true, 0x34, 0x34, 0x40));
 regs[MT6358_LDO_VSRAM_CON5 / 2] ^= 0x100;
 assert(miel_pwrap_md1_rail411_restore() == -EUCLEAN);
 assert(miel_pwrap_md1_rail411_prepare(true, 0x34, 0x34, 0x40) == -EBUSY);
 md1_rail411_state.active = false; md1_rail411_state.blocked = false;
 timeout = 1;
 assert(miel_pwrap_md1_rail411_prepare(false, 0x34, 0x34, 0x30) == -EUCLEAN);
 assert(wacs_uncertain && md1_rail411_state.blocked);
 assert(miel_pwrap_md1_rail411_restore() == -EUCLEAN);
 puts("Модель транзакций PMIC пройдена");
 return 0;
}
"""
with tempfile.TemporaryDirectory() as tmp:
    p = Path(tmp)
    (p / "test.c").write_text(prefix + body + suffix)
    subprocess.run(["cc", "-Wall", "-Werror", str(p / "test.c"), "-o", str(p / "test")], check=True)
    subprocess.run([str(p / "test")], check=True)
