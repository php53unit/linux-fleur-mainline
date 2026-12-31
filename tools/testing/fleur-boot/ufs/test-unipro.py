#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Подставляем учёт команд вместо аппаратной шины в функции из текущего ядра."""
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[4]
code = (ROOT / "drivers/ufs/host/ufs-mediatek.c").read_text()
start = code.index("static int ufs_mtk_pre_pwr_change(")
fn = code[start:code.index("\n}", start)+2]
names = sorted(set(re.findall(r"UIC_ARG_MIB\((\w+)\)", fn)))
assert "PA_TXHSADAPTTYPE" in names

model = r"""
#include <assert.h>
#include <stdbool.h>
struct ufs_mtk_host { struct { int major; } hw_ver; };
struct ufs_pa_layer_attr { int gear_tx, gear_rx, pwr_tx, pwr_rx, lane_tx, lane_rx, hs_rate; };
struct ufs_hba { struct ufs_mtk_host host; struct ufs_pa_layer_attr pwr_info; int quirks; };
static int direct, adapt, fastauto, change_rc, sync_calls;
#define ufs_mtk_adjust_sync_length(h) (++sync_calls)
#define UFSHCD_QUIRK_SKIP_DEF_UNIPRO_TIMEOUT_SETTING 1
#define FAST_MODE 1
#define FASTAUTO_MODE 4
#define PA_INITIAL_ADAPT 1
#define PA_NO_ADAPT 3
#define UIC_ARG_MIB(x) (x)
#define ufshcd_get_variant(h) (&(h)->host)
#define ufs_mtk_pmc_via_fastauto(h, p) fastauto
#define ufshcd_dme_set(h, attr, value) do { if ((attr) == PA_TXHSADAPTTYPE) direct++; } while (0)
#define ufshcd_uic_change_pwr_mode(h, m) change_rc
#define ufshcd_dme_configure_adapt(h, g, v) (adapt = (v), 0)
#define dev_err(...) ((void)0)
"""
model += "enum { " + ",".join(names) + " };\n" + fn
model += r"""
int main(void) {
    for (int version = 2; version <= 3; version++)
    for (fastauto = 0; fastauto <= 1; fastauto++)
    for (int error = 0; error <= 1; error++)
    for (int mode = 0; mode < 3; mode++) {
        struct ufs_hba h = { .host.hw_ver.major = version };
        struct ufs_pa_layer_attr req = { .gear_tx = 3, .pwr_rx = mode == 1 ? FAST_MODE :
                                             mode == 2 ? FASTAUTO_MODE : 2 };
        change_rc = error ? -5 : 0;
        direct = adapt = sync_calls = 0;
        int rc = ufs_mtk_pre_pwr_change(&h, &req);
        assert(rc == (fastauto ? change_rc : 0));
        assert(sync_calls == fastauto);
        assert(direct == (version == 3 && fastauto));
        assert(adapt == ((version < 3 || rc) ? 0 : mode ? PA_INITIAL_ADAPT : PA_NO_ADAPT));
    }
    return 0;
}
"""
with tempfile.TemporaryDirectory() as tmp:
    name = Path(tmp) / "unipro"
    subprocess.run(["cc", "-std=c11", "-Wall", "-Werror", "-x", "c", "-", "-o", name],
                   input=model.encode(), check=True)
    subprocess.run([name], check=True)
print("PASS UniPro 24")
