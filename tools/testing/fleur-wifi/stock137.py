"""Проверка путей выключения, освобождения памяти и настройки MPU в WLAN Xiaomi."""
import re
import subprocess
import sys

from stock131 import check, module

path = sys.argv[1]
wifi = module(path, "385115f0919230b01884f2d3609f47ad579d675359b85a971333368b9b122749")
check(wifi, "hifAxiRemove", "@blr mtk_wcn_consys_hw_wifi_paldo_ctrl")
check(wifi, "wlanAdapterStop", "kalIsResetting kalIsCardRemoved halHifPowerOffWifi halHifSwInfoUnInit")
check(wifi, "halHifPowerOffWifi", "nicProcessISTWithSpecifiedCount @52800140 msleep "
      "nicProcessISTWithSpecifiedCount @71018b7f @54000088 wlanSendNicPowerCtrlCmd "
      "wlanCheckWifiFunc nicDisableInterrupt @f9408ae8 @b4000068")
check(wifi, "mtk_axi_remove", "__iounmap __release_region dma_release_from_dev_coherent "
      "mtk_wcn_wmt_wlan_unreg")
check(wifi, "mtk_axi_probe", "of_reserved_mem_device_init_by_idx dma_alloc_from_dev_coherent "
      "@94000470 @360000a0 @2a1f03e1 kalSetDrvEmiMpuProtection")
check(wifi, "kalSetEmiMpuProtection", "@d65f03c0")
check(wifi, "kalSetDrvEmiMpuProtection", "@52800241 mtk_emimpu_init_region @8b3442a1 @8b334028 "
      "@d1000502 mtk_emimpu_set_addr @2a1f03e1 @2a1f03e2 mtk_emimpu_set_apc "
      "@52800041 @2a1f03e2 mtk_emimpu_set_apc @52800021 mtk_emimpu_lock_region "
      "mtk_emimpu_set_protection mtk_emimpu_free_region")

# После nicDisableInterrupt модуль проверяет дополнительный указатель BUS_INFO.
symbols = subprocess.check_output(["aarch64-linux-gnu-objdump", "-t", path], text=True)
match = re.search(r"^(\w+)\s+g\s+O\s+\.data\s+\w+\s+soc2_1x1_bus_info$", symbols, re.M)
if not match:
    raise SystemExit("V137_BUS")
slot = int(match[1], 16) + 272
data = subprocess.check_output(["aarch64-linux-gnu-objcopy", "-O", "binary", "-j", ".data", path, "/dev/stdout"])
relocs = subprocess.check_output(["aarch64-linux-gnu-objdump", "-r", "-j", ".data", path], text=True)
if data[slot:slot+8] != bytes(8) or re.search(rf"^0*{slot:x}\s", relocs, re.M):
    raise SystemExit("V137_CALLBACK")
print(f"soc2_1x1_bus_info+272 .data+{slot:#x} NULL")
for name in ("halWpdmaWaitIdle", "dma_release_from_dev_coherent", "mtk_emimpu_set_protection"):
    calls = re.findall(r"R_AARCH64_CALL26\s+" + name + r"\b", wifi)
    if len(calls) != 1:
        raise SystemExit(name)
    print(name, "direct_calls=1")
