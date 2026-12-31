"""Изменяем только рабочую копию WMT и Gen4m после адаптации v407."""
from pathlib import Path
import sys

tree = Path(sys.argv[1])
common = tree / "common/common_main"
axi = tree / "wlan/core/gen4m/os/linux/hif/axi/axi.c"


def once(path, before, after):
    text = path.read_text(encoding="utf-8")
    if text.count(before) != 1:
        raise ValueError((path, before))
    path.write_text(text.replace(before, after), encoding="utf-8")


once(common / "platform/mtk_wcn_consys_hw.c", '#include "miel-guard.inc"', r'''#include "miel-guard.inc"
#include <wmt408.h>

int miel_wmt_accept408(u32 adie)
{
    int rc = miel_emi_check407();

    if (rc)
        return rc;
    /* Детектор WMT заново включает питание. В уже работающем домене
     * принимаем только проверенный владельцем результат RF-SPI. */
    if (adie != 0x6631 || !wmt_consys_ic_ops ||
        mtk_wcn_consys_soc_chipid() != 0x6781)
        return -ENODEV;
    if (cmpxchg(&g_adie_chipid, 0U, adie))
        return -EALREADY;
    wmt_lib_set_adie_workable(1);
    return 0;
}
EXPORT_SYMBOL_GPL(miel_wmt_accept408);''')

once(common / "core/wmt_func.c", "INT32 wmt_func_wifi_ctrl(ENUM_FUNC_STATE funcState)",
     r'''#include <wmt408.h>
int miel_wmt_wifi408(int (*probe)(void))
{
    int rc = miel_emi_check407();

    if (rc)
        return rc;
    if (!probe || mtk_wcn_wlan_probe != probe || gWifiProbed ||
        mtk_wcn_wmt_ic_info_get(WMTCHIN_ADIE) != 0x6631 ||
        mtk_wcn_wmt_ic_info_get(WMTCHIN_CHIPID) != 0x6781 ||
        wmt_detect_get_chip_type() == WMT_CHIP_TYPE_COMBO)
        return -ESTALE;
    wmt_detect_set_chip_type(0x6781);
    if (wmt_detect_get_chip_type() != WMT_CHIP_TYPE_SOC)
        return -ENODEV;
    /* Ветка SoC вызывает штатный callback без обращения к SDIO. */
    rc = wmt_func_wifi_on(NULL, NULL);
    pr_info("MIEL408 WMT wifi_on=%d adie=6631\n", rc);
    return rc;
}
EXPORT_SYMBOL_GPL(miel_wmt_wifi408);

INT32 wmt_func_wifi_ctrl(ENUM_FUNC_STATE funcState)''')

once(axi, "static int hifAxiProbe(void)\n{\n\tguard(mutex)(&miel_live406_lock);\n\treturn -EACCES;",
     r'''#include <wmt408.h>
static struct task_struct *caller408;
static int hifAxiProbe(void)
{
    /* Владелец уже держит mutex. Разрешение действует ровно на один
     * синхронный callback WMT и погашается до первого обращения к HIF. */
    if (cmpxchg(&caller408, current, NULL) != current)
        return -EACCES;
    lockdep_assert_held(&miel_live406_lock);
    if (miel_emi_check407())
        return -ESTALE;
    return hifAxiProbe406(true);''')
once(axi, "ret = hifAxiProbe406(true);", r'''WRITE_ONCE(caller408, current);
    ret = miel_wmt_wifi408(hifAxiProbe);
    if (xchg(&caller408, NULL) || !g_fgDriverProbed)
        ret = ret ?: -ENXIO;''')
once(axi, "\tmtk_wcn_wmt_wlan_reg(&rWmtCb);", """\tret = mtk_wcn_wmt_wlan_reg(&rWmtCb);
\tif (ret)
\t\treturn ret;""")
