"""Готовит отдельную сборку Gen4m с временным запуском под владельцем CONNSYS."""
from pathlib import Path
import sys

path = Path(sys.argv[1])
text = path.read_text(encoding="utf-8")

start = text.index("static int hifAxiProbe(void)\n{")
end = text.index("int hifAxiRemove(void)", start)
probe = text[start:end].replace("static int hifAxiProbe(void)", "static int hifAxiProbe406(bool inherited)")
probe = probe.replace("mtk_wcn_consys_hw_wifi_paldo_ctrl(1);",
                      "if (!inherited)\n\t\tmtk_wcn_consys_hw_wifi_paldo_ctrl(1);")
probe = probe.replace("if (prChipInfo->wmmcupwron)", "if (!inherited && prChipInfo->wmmcupwron)")
probe = probe.replace("if (prChipInfo->wmmcupwroff)", "if (!inherited && prChipInfo->wmmcupwroff)")
probe = probe.replace("ASSERT(g_prPlatDev);", """if (!g_prPlatDev || !pfWlanProbe)
		return -ENODEV;""")
if probe.count("!inherited") != 4:
    sys.exit("Не совпал путь питания hifAxiProbe")
wrapper = '''#include <linux/mutex.h>
#include "gen4m-live406.h"
#include "axi-snapshot406.h"
#include "stop-dma406.h"
#include <linux/delay.h>

static DEFINE_MUTEX(miel_live406_lock);
static bool miel_live406_ready;

'''
text = text[:start] + wrapper + probe + '''static int hifAxiProbe(void)
{
	guard(mutex)(&miel_live406_lock);
	return hifAxiProbe406(false);
}

static int live_read_axi406(void *ctx, u32 off, u32 *value)
{
	if (!CSRBaseAddress || g_u4CsrSize < off + sizeof(*value) ||
	    (off != 0xbc018 && off != 0xbc020))
		return -ENODEV;
	*value = readl((u8 __iomem *)CSRBaseAddress + off);
	return 0;
}

static int live_dma_read406(void *ctx, u32 off, u32 *value)
{
	if (!CSRBaseAddress || g_u4CsrSize < off + sizeof(*value) ||
	    off != MIEL_WFDMA_CFG406)
		return -ENODEV;
	*value = readl((u8 __iomem *)CSRBaseAddress + off);
	return 0;
}

static int live_dma_write406(void *ctx, u32 off, u32 value)
{
	if (!CSRBaseAddress || g_u4CsrSize < off + sizeof(value) ||
	    off != MIEL_WFDMA_CFG406)
		return -ENODEV;
	writel(value, (u8 __iomem *)CSRBaseAddress + off);
	return 0;
}

static void live_dma_delay406(void *ctx)
{
	usleep_range(1000, 1500);
}

static int stop_live_axi406(const struct miel_gen4m_live406 *owner)
{
	const struct stop_dma406 dma = {
		.read = live_dma_read406, .write = live_dma_write406,
		.delay = live_dma_delay406,
	};
	struct axi_capture406 *snapshot = owner->axi_debug;
	int ret;

	/* Владелец ещё держит питание и отображение CSR. Значения
	 * диагностические и не участвуют в решении об остановке. */
	if (snapshot && !owner->check(owner->ctx))
		axi_snapshot406_read(&snapshot->before, live_read_axi406, NULL);
	ret = owner->quiesce(owner->ctx);
	if (!ret)
		ret = owner->check(owner->ctx);
	if (!ret)
		ret = stop_dma406_run(&dma);
	if (snapshot && !owner->check(owner->ctx))
		axi_snapshot406_read(&snapshot->after, live_read_axi406, NULL);
	return ret ?: owner->stopped(owner->ctx);
}

/* Пока владелец удерживает сеанс, пропускаем только внешние
 * переключения питания в hifAxiProbe. Ошибка остановки блокирует
 * дальнейшие действия владельца над ресурсами. */
int miel_gen4m_live406(const struct miel_gen4m_live406 *owner)
{
	int ret;

	if (!owner || !owner->check || !owner->use || !owner->quiesce || !owner->stopped)
		return -EINVAL;
	guard(mutex)(&miel_live406_lock);
	if (!miel_live406_ready || !pfWlanRemove || g_fgDriverProbed)
		return -EBUSY;
	if (owner->axi_debug)
		*owner->axi_debug = (struct axi_capture406){};
	ret = owner->check(owner->ctx);
	if (ret)
		return ret;
	ret = hifAxiProbe406(true);
	if (ret)
		return stop_live_axi406(owner) ?
			-EUCLEAN : ret;
	ret = owner->use(owner->ctx);
	/* Проверяем DMA до освобождения памяти и дескрипторов. */
	if (stop_live_axi406(owner))
		return -EUCLEAN;
	pfWlanRemove();
	g_fgDriverProbed = FALSE;
	return ret;
}
EXPORT_SYMBOL_GPL(miel_gen4m_live406);

''' + text[end:]
text = text.replace("int hifAxiRemove(void)\n{", "int hifAxiRemove(void)\n{\n\tguard(mutex)(&miel_live406_lock);", 1)
needle = "static void mtk_axi_remove(IN struct platform_device *pdev)\n{"
if text.count(needle) != 1:
    sys.exit("Не найдена точка отключения AXI")
text = text.replace(needle, needle + """
	/* Исключаем новый сеанс и дожидаемся освобождения текущего. */
	{
		guard(mutex)(&miel_live406_lock);
		miel_live406_ready = false;
	}
""")
marker = '\nexit:\n\tDBGLOG(INIT, INFO, "mtk_axi_probe() done, ret: %d'
if text.count(marker) != 1:
    sys.exit("Не найдена точка успешной привязки AXI")
text = text.replace(marker, """
	if (!ret) {
		guard(mutex)(&miel_live406_lock);
		miel_live406_ready = true;
	}
""" + marker)
if len(sys.argv) == 3:
    marker = "static int stop_live_axi406("
    fixture = Path(sys.argv[2]).read_text(encoding="utf-8")
    if text.count(marker) != 1:
        sys.exit("Не найдена точка включения тестового чтения")
    text = text.replace(marker, fixture + "\n" + marker)
path.write_text(text, encoding="utf-8")
