"""Порядок операций при включении WMT. Хеши входов проверены в run379.sh."""
from pathlib import Path
import re
import subprocess
import sys
import tarfile

from lk355 import require

root = "MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/connectivity/common/common_main/platform/"
with tarfile.open(sys.argv[1]) as archive:
    hw = archive.extractfile(root + "mtk_wcn_consys_hw.c").read().decode()
    soc = archive.extractfile(root + "mt6781.c").read().decode()
    header = archive.extractfile(root + "include/mt6781.h").read().decode()


def ordered(text, *markers):
    pos = 0
    for marker in markers:
        pos = text.index(marker, pos) + len(marker)


ordered(hw, "wmt_allocate_connsys_emi(pdev);", "memset_io(pConnsysEmiStart, 0, gConEmiSize)",
        "consys_ic_emi_mpu_set_region_protection();", "consys_ic_emi_set_remapping_reg();")
ordered(hw, "INT32 mtk_wcn_consys_hw_pwr_on(", "if (!gConEmiPhyBase)",
        "mtk_wcn_consys_hw_reg_ctrl(1, co_clock_type);")
ordered(hw, "INT32 mtk_wcn_consys_hw_reg_ctrl(", "consys_ic_reset_emi_coredump(pEmibaseaddr);",
        "consys_ic_hw_vcn18_ctrl(ENABLE);", "consys_ic_hw_reset_bit_set(ENABLE);",
        "consys_ic_hw_power_ctrl(ENABLE);", "polling_consys_ic_chipid() < 0",
        "consys_ic_wifi_ctrl_setting();", "consys_ic_hw_reset_bit_set(DISABLE);")
for hook in ("reset_emi_coredump", "hw_power_ctrl", "hw_reset_bit_set", "wifi_ctrl_setting"):
    require(f".consys_ic_{hook} = consys_{hook}," in soc, hook)
ordered(soc, "clk_prepare_enable(clk_infracfg_ao_ccif4_ap_cg);", "clk_prepare_enable(clk_scp_conn_main);")
require("memset_io(addr, 0, CONSYS_EMI_COREDUMP_MEM_SIZE);" in soc, "dump")
for name, value in (("OFFSET", "0x88000"), ("MEM_SIZE", "0xc8000")):
    require(re.search(r"^#define CONSYS_EMI_COREDUMP_" + name + r"\s+\(" + value + r"\)", header, re.M), name)
text = subprocess.check_output(["aarch64-linux-gnu-objdump", "-dr",
                                "--disassemble=mtk_wcn_consys_hw_pwr_on",
                                Path(sys.argv[2]) / "wmt_drv.ko"], text=True)
require(re.search(r"^\s*f32c:\s+R_AARCH64_CALL26\s+mtk_wcn_consys_hw_reg_ctrl$", text, re.M), "WMT")
print("V380_SOURCE_OK probe=clear_all power=dump,rail,reset,domain,chipid,wifi_ctrl,release")
