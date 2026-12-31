"""Проверяем вызовы и поля soc2_1x1 в штатных ELF без загрузки модулей."""
import re
import struct
import subprocess
import sys

from stock131 import check, module

wmt = module(sys.argv[1], "4ca66da05017f1179a7f980a3308063592b5276574719ac131ddefba3f815979")
check(wmt, "mtk_wcn_wmt_func_on", "@52800061 @97ffff2f @mtk_wcn_wmt_func_ctrl")
check(wmt, "mtk_wcn_wmt_func_ctrl", "wmt_lib_get_drv_status wmt_lib_get_free_op @5281f409 wmt_lib_put_act_op")
check(wmt, "opfunc_func_on", "wmt_lib_put_worker_op")
check(wmt, "wmt_func_wifi_on", "wmt_detect_get_chip_type @blr osal_set_bit")
path = sys.argv[2]
wifi = module(path, "385115f0919230b01884f2d3609f47ad579d675359b85a971333368b9b122749")
check(wifi, "hifAxiProbe", "mtk_wcn_consys_hw_wifi_paldo_ctrl @blr")
check(wifi, "wlanProbe", "wlanAdapterStart glBusSetIrq wlanAdapterStart")
check(wifi, "wlanAdapterStart", "wlanDownloadFW wlanCheckWifiFunc wlanOnPostFirmwareReady nicEnableInterrupt")
check(wifi, "halIsHifStateReady", "@52800020 @d65f03c0")
check(wifi, "wlanIsDriverReady", "@b9421808 kalIsResetting @1a9f17e0")
check(wifi, "wlanCheckWifiFunc", "@b9403d16 @b9403a81 kalDevRegRead @b9404288 @1ac822da "
      "@0a090354 @6b1a029f kalIsCardRemoved glSetRstReason glResetTrigger")

# Смещения 56, 60, 64 взяты из проверенных выше LDR в wlanCheckWifiFunc.
symbols = subprocess.check_output(["aarch64-linux-gnu-objdump", "-t", path], text=True)
symbol = re.search(r"^(\w+)\s+g\s+O\s+\.data\s+\w+\s+mt66xx_chip_info_soc2_1x1$", symbols, re.M)
if not symbol:
    raise SystemExit("V132_SYMBOL")
data = subprocess.check_output(["aarch64-linux-gnu-objcopy", "-O", "binary", "-j", ".data", path, "/dev/stdout"])
addr, bits, shift = struct.unpack_from("<III", data, int(symbol[1], 16) + 56)
if (addr, bits, shift) != (0x81021140, 3, 1):
    raise SystemExit("V132_CHIP")
print(f"soc2_1x1 sw_sync0={addr:#x} bits={bits} shift={shift} mask={bits << shift:#x}")
