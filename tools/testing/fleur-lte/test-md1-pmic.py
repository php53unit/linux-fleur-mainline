#!/usr/bin/env python3
"""Проверка запрета запуска MD1 при ошибке подготовки PMIC."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[3]
src = (root / "drivers/net/wwan/fleur_ccci/fleur-platform.c").read_text()
body = src[src.index("int fleur_ccci_pmic_prepare("):src.index("void clk_buf_set_by_flightmode(")]
prefix = r"""
#include <assert.h>
#include <stdbool.h>
#include <errno.h>
#include <stdio.h>
struct device { int id; };
struct fleur_ccci_platform_ops {
 int (*md1_is_off)(struct device *);
};
static struct fleur_ccci_platform_ops *platform_ops;
static struct device *md1_owner, *md1_domain;
static bool md1_powered, md1_faulted;
static int md1_lock, off, result, calls;
#define smp_load_acquire(p) (*(p))
#define mutex_lock(p) ((void)(p))
#define mutex_unlock(p) ((void)(p))
static int is_off(struct device *dev) { (void)dev; return off; }
static int fleur_md1_pmic_prepare(void) { calls++; return result; }
"""
suffix = r"""
int main(void)
{
 struct device a = {1}, b = {2};
 struct fleur_ccci_platform_ops ops = { is_off };
 assert(fleur_ccci_pmic_prepare(&a) == -EPERM);
 platform_ops = &ops; md1_owner = &a; md1_domain = &a;
 assert(fleur_ccci_pmic_prepare(&b) == -EPERM && !calls);
 md1_powered = true;
 assert(fleur_ccci_pmic_prepare(&a) == -EPERM && !calls);
 md1_powered = false; md1_faulted = true;
 assert(fleur_ccci_pmic_prepare(&a) == -EPERM && !calls);
 md1_faulted = false;
 assert(fleur_ccci_pmic_prepare(&a) == -EBUSY && !calls);
 off = 1; result = -EIO;
 assert(fleur_ccci_pmic_prepare(&a) == -EIO && calls == 1);
 result = 0;
 assert(fleur_ccci_pmic_prepare(&a) == -EPERM && calls == 1);
 md1_faulted = false;
 assert(!fleur_ccci_pmic_prepare(&a) && calls == 2);
 puts("Модель подготовки PMIC пройдена");
 return 0;
}
"""
with tempfile.TemporaryDirectory() as tmp:
    p = Path(tmp)
    (p / "test.c").write_text(prefix + body + suffix)
    subprocess.run(["cc", "-Wall", "-Werror", str(p / "test.c"), "-o", str(p / "test")], check=True)
    subprocess.run([str(p / "test")], check=True)
