"""Проверяем происхождение признаков GPS и CONNSYS на исходниках MT6781."""
import re
import sys
import tarfile
from pathlib import Path


def ordered(text, *parts):
    pos = 0
    for part in parts:
        pos = text.index(part, pos) + len(part)


refs = Path(sys.argv[1])
root = "MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/connectivity/"
with tarfile.open(refs / "mtk.tar.gz") as archive:
    def read(path):
        return archive.extractfile(root + path).read().decode()

    platform = "common/common_main/platform/"
    header = read(platform + "include/mt6781.h")
    sleep = read(platform + "mt6781.c").rsplit("INT32 consys_sleep_info_read_ctrl(", 1)[1].split("\n}", 1)[0]
    ordered(sleep, "type = 4 --> WMT_SLEEP_COUNT_GPS", "!consys_sleep_info_is_enable()",
            "CONSYS_REG_WRITE(", "(type * 2)", "CONSYS_REG_WRITE(", "(0x1 << 4)",
            "udelay(40)", "CONSYS_REG_WRITE(", "~(0x1 << 4)", "udelay(100)",
            "CONN_SLEEP_INFO_CTRL_OFFSET) >> (14 - type)")
    if not re.search(r"#define\s+CONN_SLEEP_INFO_CTRL_OFFSET\s+\(0x5c\)", header):
        raise ValueError("sleep offset")
    ordered(read(platform + "mt6781_pos_gen.c"), "GPS RC OSC control unmask conn_srcclkena_ack",
            "CONSYS_CLR_BIT", "CONSYS_GEN_CONN_ON_RC_OSC_CTL_GPS_1_OFFSET_ADDR")
    for suffix, channel in (("", "GPS"), ("2", "GPSL5")):
        driver = read(f"gps/stp_chrdev_gps{suffix}.c")
        ordered(driver, f"mtk_wcn_wmt_func_off(WMTDRV_TYPE_{channel})")
        if "gps_dl_hal_link_confirm_dma_stop" in driver:
            raise ValueError(channel)

pg = (refs / "xiaomi/drivers/clk/mediatek/clk-mt6781-pg.c").read_text()
off = pg.rsplit("int spm_mtcmos_ctrl_conn(int state)", 1)[1].split("Finish to turn off CONN", 1)[0]
for step, bit in enumerate((18, 14, 13, 16), 1):
    name = f"CONN_PROT_STEP{step}_0_ACK_MASK"
    if not re.search(r"#define\s+" + name + r"\s+\(\(0x1 << " + str(bit) + r"\)\)", pg):
        raise ValueError(name)
    status = "STA1_1" if step == 1 else "STA1"
    ordered(off, f"spm_read(INFRA_TOPAXI_PROTECTEN_{status}) & {name}")
ordered(off, *(f"CONN_PROT_STEP{i}_0_ACK_MASK" for i in range(1, 5)),
        "PWR_ISO", "PWR_CLK_DIS", "spm_read(PWR_STATUS) & CONN_PWR_STA_MASK",
        "spm_read(PWR_STATUS_2ND) & CONN_PWR_STA_MASK")
print("V349_SOURCE gps_sleep=HIF+0x5c[10] selector_writes=required protection=18,14,13,16 power_status=2")
