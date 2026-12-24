#!/usr/bin/env python3
"""Проверить захват и откат резервов на фактическом коде CCCI."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[3]
src = (root / "drivers/net/wwan/fleur_ccci/ccci_util_lib_fo.c").read_text()
callbacks = src[src.index("static int fleur_rmem_acquire("):src.index("static const struct reserved_mem_ops fleur_rmem_ops")]
claim = src[src.index("int fleur_ccci_memory_claim("):src.index("/* Проверяем метаданные")]
prefix = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
#include <string.h>
#define CONFIG_OF_RESERVED_MEM 1
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
static bool warn_on(bool x) { return x; }
#define WARN_ON(x) warn_on(x)
#define cmpxchg(p, old, new) (__sync_val_compare_and_swap(p, old, new))
typedef unsigned long resource_size_t;
struct device { void *of_node; };
struct reserved_mem { unsigned long base, size; void *priv, *ops; };
struct device_node { int id; };
static struct device_node nodes[] = {{0},{1},{2}};
static struct reserved_mem mem[] = {{4096,4096},{8192,4096},{12288,4096}};
static struct reserved_mem *fleur_md1_rmem[3];
static int fleur_rmem_ops;
static struct { unsigned long start, size; } fleur_md1_ranges[] = {
 {4096,4096},{8192,4096},{12288,4096}};
static bool fleur_md1_layout_ready = true;
static struct device *fleur_md1_memory_owner;
static int missing = -1, duplicate = -1;
static struct device_node *of_find_compatible_node(struct device_node *prev,
 const char *unused, const char *compat) {
 int i = strstr(compat, "md_mem_usage") ? 0 : strstr(compat, "nc_smem") ? 1 : 2;
 if (prev) return duplicate == i ? &nodes[i] : NULL;
 return missing == i ? NULL : &nodes[i];
}
static struct reserved_mem *of_reserved_mem_lookup(struct device_node *n) { return &mem[n->id]; }
static void of_node_put(struct device_node *n) {}
static struct device_node *of_node_get(struct device_node *n) { return n; }
"""
suffix = r"""
int main(void) {
 struct device dev = {&dev}, other = {&other};
 for (int i = 0; i < 3; i++) mem[i].ops = &fleur_rmem_ops;
 assert(!fleur_ccci_memory_claim(&dev));
 assert(fleur_ccci_memory_claim(&other) == -EBUSY);
 fleur_ccci_memory_release(&dev);
 for (int i = 0; i < 3; i++) {
  mem[i].priv = &other;
  assert(fleur_ccci_memory_claim(&dev) == -EBUSY);
  for (int j = 0; j < i; j++) assert(!mem[j].priv);
  assert(mem[i].priv == &other);
  mem[i].priv = NULL;
  missing = i;
  assert(fleur_ccci_memory_claim(&dev) == -ENODEV);
  missing = -1;
  duplicate = i;
  assert(fleur_ccci_memory_claim(&dev) == -EINVAL);
  duplicate = -1;
 }
 mem[1].size--;
 assert(fleur_ccci_memory_claim(&dev) == -EINVAL && !mem[0].priv);
 return 0;
}
"""
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp)
    (path / "test.c").write_text(prefix + callbacks + claim + suffix)
    subprocess.run(["cc", "-std=gnu11", "-Wall", "-Werror", "-Wno-unused-parameter",
                    "-Wno-sign-compare", "-Wno-missing-field-initializers",
                    str(path / "test.c"), "-o", str(path / "test")], check=True)
    subprocess.run([str(path / "test")], check=True)
print("Проверка резервов MD1 пройдена")
