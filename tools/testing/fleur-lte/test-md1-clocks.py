#!/usr/bin/env python3
"""Проверка реальных обработчиков шлюзов на модели регистров."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[3]
source = (root / "drivers/net/wwan/fleur_ccci/fleur-md1-clk.c").read_text()
body = source[source.index("struct md1_gate_desc {"):source.index("static bool md1_gate_has_root")]
prefix = r"""
#include <assert.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef uint32_t u32;
typedef uint8_t u8;
#define BIT(n) (1u << (n))
#define container_of(p, t, m) ((t *)((char *)(p) - offsetof(t, m)))
#define pr_err(...) ((void)0)
struct clk_hw { int dummy; };
struct clk_ops {
 int (*enable)(struct clk_hw *);
 void (*disable)(struct clk_hw *);
 int (*is_enabled)(struct clk_hw *);
};
struct regmap { u32 status, offset, value; int fail; };
static int regmap_write(struct regmap *m, u32 off, u32 val)
{
 m->offset = off; m->value = val;
 return m->fail;
}
static int regmap_read(struct regmap *m, u32 off, u32 *val)
{
 m->offset = off; *val = m->status; return m->fail;
}
"""
suffix = r"""
int main(void)
{
 struct regmap map = {0};
 struct md1_gate gate = { .map = &map };
 size_t i, j;
 for (i = 0; i < sizeof(md1_gates)/sizeof(md1_gates[0]); i++) {
  gate.desc = &md1_gates[i];
  assert(gate.desc->bit < 32);
  for (j = 0; j < i; j++)
   assert(strcmp(gate.desc->consumer, md1_gates[j].consumer));
  assert(md1_gate_ops.enable(&gate.hw) == 0);
  assert(map.offset == gate.desc->clear && map.value == BIT(gate.desc->bit));
  md1_gate_ops.disable(&gate.hw);
  assert(map.offset == gate.desc->set && map.value == BIT(gate.desc->bit));
  map.status = BIT(gate.desc->bit);
  assert(!md1_gate_ops.is_enabled(&gate.hw) && map.offset == gate.desc->status);
  map.status = 0;
  assert(md1_gate_ops.is_enabled(&gate.hw));
  map.fail = -5;
  assert(md1_gate_ops.enable(&gate.hw) == -5);
  assert(!md1_gate_ops.is_enabled(&gate.hw));
  map.fail = 0;
 }
 puts("Модель шлюзов MD1 пройдена");
 return 0;
}
"""
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp)
    (path / "test.c").write_text(prefix + body + suffix)
    subprocess.run(["cc", "-Wall", "-Werror", str(path / "test.c"), "-o", str(path / "test")], check=True)
    subprocess.run([str(path / "test")], check=True)
