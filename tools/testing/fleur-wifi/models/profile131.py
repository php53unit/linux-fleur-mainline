import hashlib
import sys
import tarfile
from pathlib import Path

archive = Path(sys.argv[1])
if hashlib.sha256(archive.read_bytes()).hexdigest() != "772cfe5dcb5af6e9aaf56aa391784e08091de583d7bb3bd2e4bd57f8d787c248":
    raise SystemExit("V131_SOURCE")
prefix = "MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/connectivity/"
with tarfile.open(archive) as src:
    def lines(path, start, end):
        data = src.extractfile(prefix + path).read().decode(errors="replace")
        return "\n".join(data.splitlines()[start-1:end])

    loop = lines("common/common_main/core/wmt_lib.c", 2416, 2432)
    wifi = "wlan/adaptor/wmt_cdev_wifi.c"
    end = lines(wifi, 283, 297) + "\n" + lines(wifi, 307, 307) + "\n" + lines(wifi, 309, 373)

# Вместо аппаратных вызовов учитываем каждую попытку и границу ожидания.
print("static int retry131(int hw, int sw) { int retries = 10, bRet;")
print(loop.replace("wmt_lib_hw_rst()", "(++hw131 >= hw)")
      .replace("wmt_lib_sw_rst(1)", "(++sw131 >= sw)"))
print("return bRet; }")
print("static int end131(int status, int powered, int on, int handler, int ready, int wlan_mode, int fail)")
print(end.replace("struct net_device *netdev = NULL", "int netdev = 0")
      .replace("struct PARAM_CUSTOM_P2P_SET_STRUCT", "struct mode131")
      .replace("mtk_wcn_wmt_func_on(WMTDRV_TYPE_WIFI)", "(++calls131 && on)")
      .replace("pf_set_p2p_mode == NULL", "!handler")
      .replace("pf_set_p2p_mode(netdev, p2pmode)", "(mode131 = p2pmode.u4Mode, fail)")
      .replace("dev_get_by_name(&init_net, ifname)", "(poll131++ >= ready)")
      .replace("msleep(300)", "sleep131++").replace("netdev != NULL", "netdev")
      .replace("netdev == NULL", "!netdev").replace("dev_put(netdev)", "put131++")
      .replace("up(&wr_mtx)", "unlock131++"))
