"""v407. Отложенная привязка Gen4m только внутри сеанса владельца."""
from pathlib import Path
import sys


def once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(old)
    return text.replace(old, new)


path = Path(sys.argv[1])
gl = path.parents[2] / "gl_init.c"
axi = path.read_text(encoding="utf-8")
init = gl.read_text(encoding="utf-8")
if sys.argv[2] not in ("407-guest", "407-native"):
    raise ValueError("target")
guest = sys.argv[2] == "407-guest"
# При загрузке .ko WMT ещё не удерживает оба резерва. Не обращаться к EMI
# из module_init. Однократную инициализацию вызывает владелец в своей задаче.
init = once(init, "module_init(initWlan);\nmodule_exit(exitWlan);", r"""
static int __init deferred407(void)
{
    pr_info("MIEL407 Gen4m deferred\n");
    return 0;
}
static void __exit release407(void)
{
    if (g_u4WlanInitFlag)
        exitWlan();
}
int miel_gen4m_init407(void);
int miel_gen4m_init407(void)
{
    static atomic_t started = ATOMIC_INIT(0);

    if (atomic_cmpxchg(&started, 0, 1))
        return -EALREADY;
    /* Даже после частичного probe объекты не переиспользуются до перезагрузки. */
    __module_get(THIS_MODULE);
    return initWlan();
}
EXPORT_SYMBOL_GPL(miel_gen4m_init407);
module_init(deferred407);
module_exit(release407);""")
axi = once(axi, "mtk_axi_driver.probe = mtk_axi_probe;",
           "mtk_axi_driver.driver.suppress_bind_attrs = true;\n\tmtk_axi_driver.probe = mtk_axi_probe;")
# Не допускаем второго пути запуска через callback WMT без владельца.
axi = once(axi, "return hifAxiProbe406(false);", "return -EACCES;")
axi = once(axi, "request_mem_region(g_u8CsrOffset, g_u4CsrSize, axi_name(pdev));",
           "if (!request_mem_region(g_u8CsrOffset, g_u4CsrSize, axi_name(pdev)))\n\t\treturn false;")
axi = once(axi, "CSRBaseAddress = of_iomap(node, 0);",
           "CSRBaseAddress = ioremap(g_u8CsrOffset, g_u4CsrSize);")
# Две отдельные выдачи DMA должны покрыть резерв и быть смежны также в VA.
axi = once(axi, "if (!grMem.pucRsvMemBase) {", r"""if (grMem.pucRsvMemBase) {
            u64 off = gWifiRsvMemSize - wifi_rsrv_mems[i].size;

            if (wifi_rsrv_mems[i].phy_base != grMem.pucRsvMemBase + off ||
                (u8 *)wifi_rsrv_mems[i].vir_base != (u8 *)grMem.pucRsvMemVirBase + off)
                return -ERANGE;
        } else {
            const struct reserved_mem *pool = miel_find_pool(pdev->dev.of_node, 0);

            if (!pool || pool->size != gWifiRsvMemSize ||
                pool->base != wifi_rsrv_mems[i].phy_base)
                return -ERANGE;""")
# Штатный временный путь v406 снимает интерфейс сразу после use. В v407
# удерживаем и успешный интерфейс, и неизвестный исход запуска до рестарта.
begin = axi.index("ret = hifAxiProbe406(true);")
end = axi.index("\n}", begin)
axi = axi[:begin] + r"""ret = hifAxiProbe406(true);
    if (ret) {
        pr_err("MIEL407 probe failed rc=%d, holding resources\n", ret);
        return -EUCLEAN;
    }
    return owner->use(owner->ctx) ? -EUCLEAN : 0;""" + axi[end:]
# Остановку без доказанного завершения AXI не вызываем.
axi = axi[:axi.index("static int live_read_axi406(")] + axi[axi.index("int miel_gen4m_live406("):]
if guest:
    # Проверяем настоящий путь создания и регистрации сетевого устройства.
    # В virt отсутствуют IRQ, микроконтроллер WLAN и радиотракт.
    needle = "gPrDev = prGlueInfo->prDevHandler;\n\n\t\t/* 4 <4> Setup IRQ */"
    init = once(init, needle, r"""gPrDev = prGlueInfo->prDevHandler;
        if (!of_machine_is_compatible("linux,dummy-virt") ||
            of_machine_is_compatible("mediatek,mt6781") ||
            !prGlueInfo->prAdapter || !gPrDev)
            return -ENODEV;
        prGlueInfo->prAdapter->ucHwBssIdNum = KAL_AIS_NUM;
        eth_hw_addr_random(gPrDev);
        i4DevIdx = wlanNetRegister(prWdev);
        pr_info("MIEL407 MODEL Gen4m netregister=%d firmware=simulated radio=absent\n", i4DevIdx);
        return i4DevIdx < 0 ? -ENXIO : 0;

        /* 4 <4> Setup IRQ */""")
else:
    # Без ответа WMT о реальном A-die нельзя выбирать профиль прошивки.
    axi = once(axi, "ret = hifAxiProbe406(true);",
               "if (mtk_wcn_wmt_ic_info_get(WMTCHIN_ADIE) != 0x6631)\n\t\treturn -ENODATA;\n\tret = hifAxiProbe406(true);")
path.write_text(axi, encoding="utf-8")
gl.write_text(init, encoding="utf-8")
