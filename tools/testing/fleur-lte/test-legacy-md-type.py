#!/usr/bin/env python3
"""Проверить выбор типа LK в реальной функции get_legacy_md_type."""
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[3]
source = (root / "drivers/net/wwan/fleur_ccci/ccci_util_lib_fo.c").read_text()
start = source.index("int get_legacy_md_type(int md_id)\n{")
end = source.index("\nvoid ccci_md_mem_reserve", start)
function = source[start:end]
header = root / "drivers/net/wwan/fleur_ccci"
prelude = r"""
#include <assert.h>
#include "fleur-md-support.h"
#define CONFIG_FLEUR_CCCI 1
#define LEGACY_UBIN_START_ID 8
#define LEGACY_UBIN_END_ID 26
#define MD_CAP_ENHANCE 0x5a000000
#define MD_CAP_MASK 0x7f
static unsigned int s_g_lk_load_img_status;
#define LK_LOAD_MD_EN 1
static int support, lk;
static int get_md_img_type(int id) { return lk; }
static int get_md_type_from_lk(int id) { return lk; }
static int get_modem_support_cap(int id) { return support; }
#define CCCI_UTIL_INF_MSG(...) ((void)0)
#define MD_SYS1 0
#define ARRAY_SIZE(x) (sizeof(x)/sizeof(x[0]))
#define MD_CAP_GSM (1 << 0)
#define MD_CAP_TDS_CDMA (1 << 1)
#define MD_CAP_WCDMA (1 << 2)
#define MD_CAP_TDD_LTE (1 << 3)
#define MD_CAP_FDD_LTE (1 << 4)
#define MD_CAP_CDMA2000 (1 << 5)
#define MD_CAP_NR (1 << 6)
int get_legacy_md_type(int md_id);
"""
test = r"""
int main(void) {
    support = 1; lk = 12; s_g_lk_load_img_status = 1;
    assert(get_legacy_md_type(0) == 12);
    assert(is_cdma2000_enable(0));
    assert(get_wm_bitmap_for_ubin() == 0x3f);
    s_g_lk_load_img_status = 0;
    assert(get_legacy_md_type(0) == 1);
    support = 9; s_g_lk_load_img_status = 1;
    assert(get_legacy_md_type(0) == 9);
    assert(!is_cdma2000_enable(0));
    assert(check_md_type(9) == 9);
    assert(ubin_md_support_id_to_rat(9) == 0x1d);
    assert(get_wm_bitmap_for_ubin() == 0x39);
    return 0;
}
"""
table = source[source.index("#define MD_CAP_GSM_AT_MD"):source.index("#define LEGACY_UBIN_START_ID")]
helpers = source[source.index("static unsigned int compatible_convert("):
                 source.index("static int find_ccci_tag_inf(")]
wm = source[source.index("unsigned int get_wm_bitmap_for_ubin(void)\n{"):
            source.index("int get_ubin_img_type(void)")]
check = source[source.index("int check_md_type(int data)\n{"):start]
code = prelude + table + helpers + wm + check + function + test
if sys.argv[1:] == ["--emit-c"]:
    print(code)
    sys.exit(0)
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp)
    (path / "test.c").write_text(code)
    subprocess.run(["cc", "-Wall", "-Wno-unused-parameter", "-I", str(header),
                    str(path / "test.c"), "-o", str(path / "test")], check=True)
    subprocess.run([str(path / "test")], check=True)
