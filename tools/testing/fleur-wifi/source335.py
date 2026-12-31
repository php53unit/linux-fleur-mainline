"""Извлекаем обработчик чтения WMT из локального комплекта v19."""
from hashlib import sha256
from pathlib import Path
import sys

root = Path(sys.argv[1]) / "check/vendor/mediatek/kernel_modules/connectivity/common/common_main"


def checked(name, digest):
    raw = (root / name).read_bytes()
    if sha256(raw).hexdigest() != digest:
        raise SystemExit(f"unexpected input: {name}")
    return raw.decode("utf-8")


core = checked("core/wmt_core.c", "a96c09ab2c6c580ad1975a6219ccf8b22b4cf4a8b23be8e33b5f2504dd064a8e")
ic = checked("core/include/wmt_ic.h", "6677995be21cfad11b6a95d4aee6a7a43b4a7e8d941c75388f2f5b6b0482b02d")
soc = checked("platform/mt6781.c", "d6155cd61ea39ac75ced7fc73c4db242b2b0e30bcebee82d3a9044efea95fcb3")
pos = core.index("enable WMT_STP_CONF_EN fail")
pos = core.index("iRet = wmt_core_hw_check();", pos)
core.index("wmt_core_reg_rw_raw(0, GEN_HCR, &chipid, GEN_HCR_MASK)", pos)
pos = soc.index("irq_config.irq_callback = consys_conn2ap_sw_irq_clear;")
soc.index("connsys_dedicated_log_path_apsoc_init(", pos)
defs = [line for line in ic.splitlines() if line.startswith(
    ("#define GEN_CONFG_BASE ", "#define GEN_HCR ", "#define GEN_HCR_MASK "))]
start = core.index("static UINT8 WMT_SET_REG_CMD[]")
end = core.index("\n};", core.index("static UINT8 WMT_SET_REG_RD_EVT[]", start)) + 3
func = core.index("INT32 wmt_core_reg_rw_raw(UINT32 isWrite, UINT32 offset, PUINT32 pVal, UINT32 mask)\n{")
Path("reg335.inc").write_text("\n".join(defs) + "\n" + core[start:end] + "\n" +
                              core[func:core.index("\n}", func) + 2] + "\n", encoding="utf-8")
print("V335_SOURCE stp=enabled first_check=GEN_HCR irq_callback=log")
loop = core.index("static INT32 opfunc_lpbk(P_WMT_OP pWmtOp)\n{")
Path("loop335.inc").write_text(core[loop:core.index("\n}", loop) + 2] + "\n", encoding="utf-8")
