// SPDX-License-Identifier: GPL-2.0-only
/* Модель дерева устройств для проверки допуска A. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef uint32_t u32;
struct device_node { int unused; };
struct device_driver { const char *name; };
struct device { struct device_driver *driver; };
struct platform_device { struct device dev; };
static struct device_node node;
static struct device_node *of_chosen = &node;
static struct device_driver driver = { "ufshcd-mtk" };
static struct platform_device platform = { { &driver } };
static const char *args;
static u32 regs[4];
static bool board, present, available, compatible, bound, device_present;
static bool of_machine_is_compatible(const char *s) { (void)s; return board; }
static const void *of_get_property(struct device_node *n, const char *s, int *len)
{
    (void)n; (void)s;
    *len = args ? strlen(args) + 1 : 0;
    return args;
}
static struct device_node *of_find_node_by_path(const char *s)
{
    assert(!strcmp(s, "/soc/ufshci@11270000"));
    return present ? &node : NULL;
}
static bool of_device_is_available(struct device_node *n) { (void)n; return available; }
static bool of_device_is_compatible(struct device_node *n, const char *s)
{
    (void)n; (void)s; return compatible;
}
static int of_property_read_u32_array(struct device_node *n, const char *s, u32 *v, int count)
{
    (void)n; (void)s; assert(count == 4); memcpy(v, regs, sizeof(regs)); return 0;
}
static struct platform_device *of_find_device_by_node(struct device_node *n)
{
    (void)n; return device_present ? &platform : NULL;
}
static void of_node_put(struct device_node *n) { (void)n; }
static void put_device(struct device *d) { (void)d; }
static bool device_is_bound(struct device *d) { (void)d; return bound; }

#define MIEL_UFS_A_TEST
#include "ufs-a.h"

int main(void)
{
    args = "console=x androidboot.slot_suffix=_a quiet";
    board = present = available = compatible = bound = device_present = true;
    regs[1] = 0x11270000; regs[3] = 0x2300;
    assert(miel_ufs_a());
    args = "androidboot.slot_suffix=_b"; assert(!miel_ufs_a());
    args = "androidboot.slot_suffix=_a androidboot.slot_suffix=_a"; assert(!miel_ufs_a());
    args = "androidboot.slot_suffix=_aX"; assert(!miel_ufs_a());
    args = "androidboot.slot_suffix=_a";
    board = false; assert(!miel_ufs_a()); board = true;
    present = false; assert(!miel_ufs_a()); present = true;
    available = false; assert(!miel_ufs_a()); available = true;
    compatible = false; assert(!miel_ufs_a()); compatible = true;
    regs[1]++; assert(!miel_ufs_a()); regs[1]--;
    device_present = false; assert(!miel_ufs_a()); device_present = true;
    bound = false; assert(!miel_ufs_a()); bound = true;
    driver.name = "other"; assert(!miel_ufs_a());
    puts("MIEL UFS A: проверки пройдены");
    return 0;
}
