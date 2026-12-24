#!/usr/bin/env python3
"""Проверить фактический код включения часов с отказом каждого шага."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[3]
source = (root / "drivers/net/wwan/fleur_ccci/md_sys1_platform.c").read_text()
function = source[source.index("int ccci_set_clk_cg("):source.index("\nvoid ccci_set_clk_by_id(")]
preamble = r"""
#include <assert.h>
#include <errno.h>
#include <string.h>
#include <stddef.h>
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define IS_ERR_OR_NULL(p) (!(p))
#define CCCI_NORMAL_LOG(...) ((void)0)
#define CCCI_ERROR_LOG(...) ((void)0)
#define CCIF_HIF_ID 1
struct md_hw_info { void *md_ccif4_base; };
struct ccci_modem { int index; struct md_hw_info *hw_info; };
struct clk { int id; };
struct node { struct clk *clk_ref; const char *clk_name; };
static struct clk clocks[] = {{0},{1},{2},{3},{4}};
static struct node clk_table[] = {{NULL,"main"},{NULL,"unused"},
 {&clocks[2],"infra-ccif-ap"},{&clocks[3],"other"},{&clocks[4],"infra-ccif4-md"}};
static int refs[5], fail, irq, ready, devapc_check_flag;
static void *infra_ao_base;
static int clk_prepare_enable(struct clk *c) {
 if (c->id == fail) return -EIO;
 refs[c->id]++; return 0;
}
static void clk_disable_unprepare(struct clk *c) { assert(refs[c->id] > 0); refs[c->id]--; }
static void ccif_set_irq_on_poweron(int id) { irq++; }
static void ccif_set_irq_on_poweroff(int id) { irq--; }
static void ccif_write32(void *p, int off, int v) { ready = v; }
static void ccci_write32(void *p, int off, int v) {}
static void udelay(int us) {}
"""
test = r"""
int main(void) {
 struct md_hw_info hw = {0}; struct ccci_modem md = {0, &hw};
 for (fail = 2; fail <= 4; fail++) {
  assert(ccci_set_clk_cg(&md, 1) == -EIO);
  assert(!refs[2] && !refs[3] && !refs[4] && !irq && !ready && !devapc_check_flag);
 }
 fail = -1; clk_table[3].clk_ref = NULL;
 assert(ccci_set_clk_cg(&md, 1) == -ENODEV && !refs[2]);
 clk_table[3].clk_ref = &clocks[3];
 assert(!ccci_set_clk_cg(&md, 1) && irq == 1 && ready == 1);
 assert(!ccci_set_clk_cg(&md, 0) && !irq && !ready);
 assert(!refs[2] && !refs[3] && !refs[4] && !devapc_check_flag);
 assert(!ccci_set_clk_cg(&md, 1) && irq == 1);
 ccci_abort_clk_cg();
 assert(!irq && !ready && !devapc_check_flag);
 assert(!refs[2] && !refs[3] && !refs[4]);
 return 0;
}
"""
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp)
    (path / "test.c").write_text(preamble + function + test)
    subprocess.run(["cc", "-Wall", "-Werror", "-Wno-unused-parameter", "-Wno-sign-compare",
                    str(path / "test.c"), "-o", str(path / "test")], check=True)
    subprocess.run([str(path / "test")], check=True)
print("Откат часов проверен")
