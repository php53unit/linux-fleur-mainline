#!/usr/bin/env python3
"""Проверка штатной таблицы CCB и границ записи до запуска MD1."""
from pathlib import Path
import subprocess
import sys
import tempfile

d = Path(__file__).resolve().parents[3] / "drivers/net/wwan/fleur_ccci"
driver = (d / "modem_sys1.c").read_text()
platform = (d / "ccci_platform.c").read_text()
core = (d / "vendor/src/inc/ccci_core.h").read_text()
mem = (d / "vendor/src/inc/ccci_modem.h").read_text()
start = driver[driver.index("static int md_cd_start("):driver.index("static int check_power_off_en(")]
assert (start.index("ccci_md_clear_smem(md->index, 1)") <
        start.index("fleur_ccb_prepare(md)") < start.index("md_start_platform(md)") <
        start.index("md_cd_power_on(md)") < start.index("md_cd_let_md_go(md)"))
prefix = r"""
#include <stdbool.h>
#include <stdint.h>
#include <assert.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
#define __iomem
#define pr_info(...) ((void)0)
#define kcalloc(n,s,f) (fail_alloc ? NULL : calloc(n,s))
#define kfree free
#define P_CORE 0
#define MD_SYS1 0
#define ARRAY_SIZE(x) (sizeof(x)/sizeof((x)[0]))
enum { SMEM_USER_CCB_START=1, SMEM_USER_CCB_DHL=1, SMEM_USER_CCB_MD_MONITOR,
       SMEM_USER_CCB_META, SMEM_USER_RAW_CCB_CTRL };
typedef uint32_t u32;
typedef uint64_t phys_addr_t;
"""
io = r"""
struct ccci_modem { int index; struct ccci_mem_layout mem_layout; };
static u32 nc[0x20000/4], data[0x200000/4];
static int writes, reads, fence, corrupt, fail_alloc, missing;
static struct ccci_smem_region regions[5];
static struct ccci_smem_region *ccci_md_get_smem_by_user_id(int md, unsigned id)
{
    assert(!md && id>=1 && id<=4);
    return id==missing ? NULL : &regions[id];
}
static void writel(u32 word, void *p)
{
    assert(!fence && writes<320 && p==nc+0x18000/4+writes);
    writes++;
    *(u32 *)p=word;
}
static void wmb(void) { assert(writes==320); fence++; }
static u32 readl(void *p)
{
    assert(fence==1 && p==nc+0x18000/4+reads);
    reads++;
    return *(u32 *)p ^ (reads==corrupt);
}
"""
tests = r"""
static void region(struct ccci_mem_region *bank, unsigned id, u32 off, u32 size)
{
    regions[id]=(struct ccci_smem_region){
        .id=id,.offset=off,.size=size,.base_ap_view_phy=bank->base_ap_view_phy+off,
        .base_md_view_phy=bank->base_md_view_phy+off,.base_ap_view_vir=bank->base_ap_view_vir+off
    };
}
int main(void)
{
    struct ccci_ccb_config orig[20];
    assert(ccb_configs_len==20);
    memcpy(orig,ccb_configs,sizeof(orig));
    memset(data,0x77,sizeof(data));
    for (int t=0;t<22;t++) {
        struct ccci_modem md={0};
        struct ccci_mem_region *a=&md.mem_layout.md_bank4_noncacheable_total;
        struct ccci_mem_region *b=&md.mem_layout.md_bank4_cacheable_total;
        *a=(struct ccci_mem_region){0x40000000,0x8e000000,nc,sizeof(nc)};
        *b=(struct ccci_mem_region){0x48000000,0x8c000000,data,sizeof(data)};
        region(a,4,0x18000,4096);
        region(b,1,0,0x70000);
        region(b,2,0x70000,0x8000);
        region(b,3,0x78000,0x100000);
        memset(nc,0x55,sizeof(nc));
        memcpy(ccb_configs,orig,sizeof(orig));
        ccb_configs_len=20;
        writes=reads=fence=corrupt=missing=fail_alloc=0;
        switch (t) {
        case 0:break;
        case 1:corrupt=1;break;
        case 2:corrupt=320;break;
        case 3:missing=4;break;
        case 4:missing=3;break;
        case 5:regions[4].size=1279;break;
        case 6:regions[4].base_ap_view_vir=data;break;
        case 7:regions[4].base_md_view_phy+=32;break;
        case 8:regions[1].base_ap_view_phy+=32;break;
        case 9:regions[2].offset-=32;break;
        case 10:b->size=0x177fff;break;
        case 11:a->size=0x17fff;break;
        case 12:ccb_configs_len--;break;
        case 13:ccb_configs[19].dl_page_size=0;break;
        case 14:ccb_configs[1].ul_page_size=127;break;
        case 15:ccb_configs[19].ul_buff_size=0xffffffe0U;break;
        case 16:ccb_configs[0].dl_buff_size-=1024;break;
        case 17:ccb_configs[18].user_id=1;break;
        case 18:ccb_configs[11].ul_buff_size=0;break;
        case 19:fail_alloc=1;break;
        case 20:ccb_configs[2].dl_buff_size++;break;
        case 21:md.index=1;break;
        }
        int ret=fleur_ccb_prepare(&md);
        if (t==0) {
            assert(!ret && writes==320 && reads==320 && fence==1);
            for (int j=0;j<20;j++) {
                u32 *h=nc+0x18000/4+j*16;
                for (int k=0;k<5;k++) assert(!h[k] && !h[k+8]);
                assert(h[5]==orig[j].dl_page_size && h[6]==orig[j].dl_buff_size);
                assert(h[13]==orig[j].ul_page_size && h[14]==orig[j].ul_buff_size);
                assert(h[7]==0xeeff0011 && h[15]==0xeeff0011);
            }
        } else if (t<=2) assert(ret==-EIO && reads==corrupt);
        else assert(ret<0 && !writes && !reads);
        for (unsigned i=0;i<ARRAY_SIZE(nc);i++)
            if (i<0x18000/4 || i>=0x18000/4+320) assert(nc[i]==0x55555555);
    }
    for (unsigned i=0;i<ARRAY_SIZE(data);i++) assert(data[i]==0x77777777);
    puts("FLEUR_CCB_OK cases=22 headers=20 bytes=1280");
}
"""
source = (prefix + core[core.index("struct ccci_ccb_config {"):core.index("struct ccci_ccb_debug {")] +
          mem[mem.index("struct ccci_mem_region {"):mem.index("enum{", mem.index("struct ccci_mem_layout {"))] +
          platform[platform.index("#define DUMMY_PAGE_SIZE"):platform.index("sizeof(struct ccci_ccb_config);")+
                   len("sizeof(struct ccci_ccb_config);")] + io +
          driver[driver.index("#define FLEUR_CCB_COUNT"):driver.index("static int md_cd_start(")] + tests)
if sys.argv[1:] == ["--emit-c"]:
    print(source)
else:
    with tempfile.TemporaryDirectory() as tmp:
        binary = Path(tmp) / "check"
        subprocess.run(["cc", "-Wall", "-Werror", "-x", "c", "-", "-o", binary],
                       input=source, text=True, check=True)
        subprocess.run([binary], check=True)
