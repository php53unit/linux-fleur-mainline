#!/usr/bin/env python3
"""Проверить публикацию заголовка CCIF и отсутствие SRAM."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[3]
source = (root / "drivers/net/wwan/fleur_ccci/ccci_hif_ccif.c").read_text()
start = source.index("void *ccif_hif_fill_rt_header(")
end = source.index("\n}", start) + 2
function = source[start:end]
prefix = r"""
#include <assert.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
typedef uint32_t u32;
struct ccci_header { u32 data[2], channel, reserved; };
struct layout { struct ccci_header up_header; u32 ap_rt_data; };
struct md_ccif_ctrl { struct layout *ccif_sram_layout; int traffic_info; };
static struct md_ccif_ctrl *ctrl;
static void *ccci_hif_get_by_id(unsigned char id) { (void)id; return ctrl; }
#define ccif_write32(b, a, v) (*(u32 *)((char *)(b) + (a)) = (v))
#define ccif_read32(b, a) (*(u32 *)((char *)(b) + (a)))
#define MD_INIT_CHK_ID 0x5555ffffu
#define OUT 1
#define ccci_md_add_log_history(...) ((void)0)
"""
tests = r"""
int main(void)
{
    struct layout memory = {0};
    struct md_ccif_ctrl instance = {0};
    assert(!ccif_hif_fill_rt_header(0, 64, 1, 0));
    ctrl = &instance;
    assert(!ccif_hif_fill_rt_header(0, 64, 1, 0));
    instance.ccif_sram_layout = &memory;
    assert(ccif_hif_fill_rt_header(0, 64, 1, 0) == &memory.ap_rt_data);
    assert(memory.up_header.data[0] == 0);
    assert(memory.up_header.data[1] == 64);
    assert(memory.up_header.channel == 1);
    assert(memory.up_header.reserved == MD_INIT_CHK_ID);
    puts("Заголовок CCIF проверен");
}
"""
with tempfile.TemporaryDirectory() as tmp:
    p = Path(tmp)
    (p / "test.c").write_text(prefix + function + tests)
    subprocess.run(["cc", "-std=gnu11", "-Wall", "-Werror", "-Wno-unused-parameter",
                    "-Wno-unused-but-set-variable", str(p / "test.c"),
                    "-o", str(p / "test")], check=True)
    subprocess.run([str(p / "test")], check=True)
