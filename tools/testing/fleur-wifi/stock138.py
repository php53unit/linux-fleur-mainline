"""Сверка таблицы MT6781 и пути сброса по штатному модулю WMT."""
import re
import subprocess
import sys

from stock131 import check, module

path = sys.argv[1]
wmt = module(path, "4ca66da05017f1179a7f980a3308063592b5276574719ac131ddefba3f815979")
check(wmt, "consys_hw_power_ctrl", "osal_lock_unsleepable_lock osal_unlock_unsleepable_lock "
      "clk_disable clk_unprepare __const_udelay clk_disable clk_unprepare")
check(wmt, "mtk_wcn_consys_hw_rst", "@f9409508 @52800020 @d63f0100 @2a1f03e0 "
      "mtk_wcn_consys_hw_reg_ctrl @52800020 mtk_wcn_consys_hw_reg_ctrl "
      "@f9409508 @2a1f03e0 @d63f0100")
check(wmt, "consys_set_pdma_axi_rready_force_high", "@b4000128 @b9415509 @34000060 "
      "@321f0129 @36080089 @121e7929 @b9015509")

# Связываем косвенные вызовы с таблицей именно MT6781.
symbols = subprocess.check_output(["aarch64-linux-gnu-nm", path], text=True)
relocs = subprocess.check_output(["aarch64-linux-gnu-objdump", "-r", "-j", ".data", path], text=True)
addresses = {name: int(addr, 16) for addr, name in
             re.findall(r"^([0-9a-f]+) [Dt] (\w+)$", symbols, re.M)}
for offset, name in [(24, "consys_hw_power_ctrl"), (296, "consys_set_pdma_axi_rready_force_high")]:
    slot = addresses["consys_ic_ops_mt6781"] + offset
    target = addresses[name]
    if not re.search(rf"^0*{slot:x}\s+R_AARCH64_ABS64\s+\.text\+0x0*{target:x}$", relocs, re.M):
        raise SystemExit(name)
    print(f"consys_ic_ops_mt6781+{offset} {name}")
