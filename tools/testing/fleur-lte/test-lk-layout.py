#!/usr/bin/env python3
"""Проверка валидатора LK на синтетических тегах, без оборудования."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[3]
source = (root / "drivers/net/wwan/fleur_ccci/ccci_util_lib_fo.c").read_text()

def definition(name):
    start = source.index("struct " + name + " {")
    return source[start:source.index("};", start) + 2] + "\n"

validator = source[source.index("static int __init fleur_validate_lk_layout("):
                   source.index("static int __init collect_lk_boot_arguments(")]
prefix = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#undef errno
#define CCCI_TAG_NAME_LEN_V2 64
typedef uint32_t u32;
typedef uint64_t u64;
typedef uint64_t phys_addr_t;
typedef uint64_t resource_size_t;
static struct { resource_size_t start, size; const char *name; } fleur_md1_ranges[3];
static bool fleur_md1_layout_ready;
typedef unsigned char u8;
#define __init
#define __iomem
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define memcpy_fromio memcpy
#define check_add_overflow(a, b, p) __builtin_add_overflow(a, b, p)
"""
structs = "".join(definition(n) for n in
                  ("_ccci_tag_v2", "_modem_info", "_smem_layout", "_csmem_item"))
helpers = r"""
static u8 tags[2048];
static void *s_g_lk_inf_base = tags;
static unsigned int s_g_lk_info_tag_version = 3, s_g_tag_cnt = 4;
static unsigned int s_g_tag_inf_size = sizeof(tags);
static phys_addr_t s_g_tag_phy_addr = 0xbff70000;
static bool ccci_is_reserved_range(phys_addr_t base, unsigned int size,
                                    const char *type, bool *no_map)
{
    struct range { const char *type; u64 base, size; } ranges[] = {
        {"mediatek,ccci_tag_mem", 0xbff70000, 0x10000},
        {"mediatek,md_mem_usage", 0xa2000000, 0x08000000},
        {"mediatek,ap_md_nc_smem", 0x8e000000, 0x700000},
        {"mediatek,ap_md_c_smem", 0x8c000000, 0x16a0000},
    };
    *no_map = !strcmp(type, "mediatek,ccci_tag_mem");
    for (unsigned int i = 0; i < ARRAY_SIZE(ranges); i++)
        if (!strcmp(type, ranges[i].type) && size && base >= ranges[i].base &&
            base - ranges[i].base < ranges[i].size &&
            size <= ranges[i].size - (base - ranges[i].base)) return true;
    return false;
}
static int find_ccci_tag_inf(char *name, char *out, unsigned int size)
{
    u32 off = 0;
    for (unsigned int i = 0; i < s_g_tag_cnt; i++) {
        struct _ccci_tag_v2 tag;
        memcpy(&tag, tags + off, sizeof(tag));
        if (!strcmp(tag.tag_name, name)) {
            unsigned int n = tag.data_size < size ? tag.data_size : size;
            memcpy(out, tags + tag.data_offset, n);
            return (int)n;
        }
        off = tag.next_tag_offset;
    }
    return -ENOENT;
}
"""
suffix = r"""
static void setup(void)
{
    const char *names[] = {"hdr_count", "hdr_tbl_inf", "smem_layout",
                           "md1_bank4_cache_info"};
    u32 count = 1;
    struct _modem_info md = {.base_addr = 0xa2000000, .size = 0x08000000};
    struct _smem_layout smem = {.base_addr = 0x8e000000, .ap_md1_smem_size = 0x700000};
    struct _csmem_item cache = {.csmem_buffer_addr = 0x8c000000,
                               .csmem_buffer_size = 0x16a0000, .item_cnt = 1};
    const void *data[] = {&count, &md, &smem, &cache};
    unsigned int sizes[] = {sizeof(count), sizeof(md), sizeof(smem), sizeof(cache)};
    unsigned int off = 512;
    memset(tags, 0, sizeof(tags));
    for (unsigned int i = 0; i < 4; i++) {
        struct _ccci_tag_v2 tag = {0};
        strcpy(tag.tag_name, names[i]);
        tag.data_offset = off;
        tag.data_size = sizes[i];
        tag.next_tag_offset = (i + 1) * sizeof(tag);
        memcpy(tags + i * sizeof(tag), &tag, sizeof(tag));
        memcpy(tags + off, data[i], sizes[i]);
        off += sizes[i];
    }
}
int main(void)
{
    struct _ccci_tag_v2 *tag = (void *)tags;
    setup();
    assert(fleur_validate_lk_layout() == 0);
    tag->next_tag_offset = 0;
    assert(fleur_validate_lk_layout() == -EINVAL);
    setup();
    tag->data_offset = sizeof(tags);
    assert(fleur_validate_lk_layout() == -EINVAL);
    setup();
    tag->data_size = sizeof(tags);
    assert(fleur_validate_lk_layout() == -EINVAL);
    setup();
    memset(tag->tag_name, 'x', sizeof(tag->tag_name));
    assert(fleur_validate_lk_layout() == -EINVAL);
    setup();
    u32 md_off;
    memcpy(&md_off, &tag[1].data_offset, sizeof(md_off));
    u64 wrong = 0xb0000000;
    memcpy(tags + md_off, &wrong, sizeof(wrong));
    assert(fleur_validate_lk_layout() == -EINVAL);
    puts("Проверки LK пройдены");
}
"""
with tempfile.TemporaryDirectory() as tmp:
    c, exe = Path(tmp) / "test.c", Path(tmp) / "test"
    c.write_text(prefix + structs + helpers + validator + suffix)
    subprocess.run(["cc", "-std=gnu11", "-Wall", "-Werror", str(c), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
