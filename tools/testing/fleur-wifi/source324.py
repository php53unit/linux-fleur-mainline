"""Сверка порядка вызовов в фиксированном архиве MiCode без распаковки на диск."""
import hashlib
import sys
import tarfile
from pathlib import Path

path = Path(sys.argv[1])
if hashlib.sha256(path.read_bytes()).hexdigest() != "772cfe5dcb5af6e9aaf56aa391784e08091de583d7bb3bd2e4bd57f8d787c248":
    raise SystemExit("archive mismatch")
root = "MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/connectivity/"
common = "common/common_main/"


def ordered(name, *markers):
    text = archive.extractfile(root + name).read().decode()
    pos = 0
    for marker in markers:
        index = text.find(marker, pos)
        if index < 0:
            raise SystemExit(f"{name}: {marker}")
        pos = index + len(marker)


with tarfile.open(path) as archive:
    ordered(common + "platform/mtk_wcn_consys_hw.c",
            "memset_io(pConnsysEmiStart, 0, gConEmiSize)",
            "consys_ic_emi_mpu_set_region_protection();",
            "consys_ic_emi_set_remapping_reg();", "mtk_wcn_consys_hw_restore(",
            "consys_ic_emi_mpu_set_region_protection();")
    ordered("wlan/adaptor/wmt_cdev_wifi.c", "ssize_t WIFI_write(",
            "mtk_wcn_wmt_func_on(WMTDRV_TYPE_WIFI)")
    ordered(common + "core/wmt_exp.c", "bOffload = (type == WMTDRV_TYPE_WIFI)",
            "if (bExplicitPwrOn)", "mtk_wcn_wmt_pwr_on();", "pOp->op.opId = opId;",
            "wmt_lib_put_act_op(pOp)", "mtk_wcn_wmt_func_ctrl(type, WMT_OPID_FUNC_ON)")
    ordered(common + "core/wmt_core.c", "opfunc_func_on(P_WMT_OP pWmtOp)\n{",
            "opfunc_pwr_on(pWmtOp)", "pOp->op.opId = WMT_OPID_WLAN_PROBE",
            "wmt_lib_put_worker_op(pOp)", "opfunc_wlan_probe(P_WMT_OP pWmtOp)\n{",
            "wmt_lib_wlan_lock_aquire()", "gpWmtFuncOps[drvType]->func_on",
            "gMtkWmtCtx.eDrvStatus[drvType] = DRV_STS_FUNC_ON")
    ordered(common + "core/wmt_func.c", "wmt_func_wifi_on(P_WMT_IC_OPS pOps, P_WMT_GEN_CONF pConf)\n{",
            "WMT_CHIP_TYPE_COMBO", "(*mtk_wcn_wlan_probe) ()")
    ordered("gps/stp_chrdev_gps.c", "mtk_wcn_wmt_func_on(WMTDRV_TYPE_GPS)",
            "mtk_wcn_wmt_func_off(WMTDRV_TYPE_GPS)", "#ifdef CONFIG_MTK_GPS_EMI", "mtk_gps_emi_init();")
    ordered("gps/stp_chrdev_gps2.c", "mtk_wcn_wmt_func_on(WMTDRV_TYPE_GPSL5)")
    ordered("gps/gps_emi.c", "down(&fw_dl_mtx)", "mtk_wcn_consys_gps_memory_reserve();",
            "gps_emi_mpu_set_region_protection(GPS_EMI_MPU_REGION)", "up(&fw_dl_mtx)",
            "case IOCTL_EMI_MEMORY_INIT:", "mtk_wcn_consys_gps_emi_init();")
print("V324_SOURCE gps=GPS,GPSL5,EMI_IOCTL wifi=power,func_on,worker,probe")
