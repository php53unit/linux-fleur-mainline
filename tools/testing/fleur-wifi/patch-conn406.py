"""Точка входа WLAN в копии v405. Аппаратный поставщик нужен отдельно."""
from pathlib import Path
import sys

path = Path(sys.argv[1])
text = path.read_text(encoding="utf-8")
anchor = """		if (h->reset_status(h->ctx) != 0 && status == CONN_OK)
			status = CONN_MCU_DEASSERT_FAIL;
		rc = h->mcu_set(h->ctx, true);"""
if text.count(anchor) != 1:
    sys.exit("Не найдена точка передачи управления после ответа MCU")
text = text.replace('#include <linux/of.h>',
                    '#include <linux/of.h>\n#include "gen4m-live406.h"\n#include "rom-live406.h"')
text = text.replace("struct conn_hw {", "struct conn_hw {\n\tconst struct rom_live406 *live;")
text = text.replace(anchor, """		st = h->reset_status(h->ctx);
		if (st != 0 && status == CONN_OK)
			status = CONN_MCU_DEASSERT_FAIL;
		if (status == CONN_OK && h->live) {
			rc = rom_live406_run(h->live, r->mcu_post, r->emi.mask, st);
			if (rc == -EUCLEAN) {
				/* Без подтверждения остановки пропускаем сброс
				 * и отключение питания. Владелец блокирует сеанс. */
				r->status = CONN_WLAN_DRAIN_FAIL;
				goto out;
			}
			if (rc)
				status = CONN_WLAN_HANDOFF_FAIL;
		}
		rc = h->mcu_set(h->ctx, true);""")
text = text.replace("	CONN_MCU_FAULT,", "	CONN_MCU_FAULT,\n\tCONN_WLAN_DRAIN_FAIL,\n\tCONN_WLAN_HANDOFF_FAIL,")
text = text.replace("	case CONN_MCU_FAULT:", """	case CONN_WLAN_DRAIN_FAIL:
		return "wlan-drain-fail";
	case CONN_WLAN_HANDOFF_FAIL:
		return "wlan-handoff-fail";
	case CONN_MCU_FAULT:""")
restore = """	if ((r->reprot_prot != 0x56000 || r->reprot_ack != 0x56000) &&
	    status == CONN_OK)
		status = CONN_REPROTECT_TIMEOUT;
	goto restore_act;"""
if text.count(restore) != 1:
    sys.exit("Не найдена проверка повторной защиты шины")
text = text.replace(restore, """	if (r->reprot_prot != 0x56000 || r->reprot_ack != 0x56000) {
		r->status = CONN_REPROTECT_TIMEOUT;
		goto out;
	}
	goto restore_act;""")
# Диагностический суффикс относится только к захвату этого запуска.
text = text.replace('#include "rom-live406.h"', '#include "rom-live406.h"\n#include "axi-snapshot406.h"')
text = text.replace("struct conn_result {", "struct conn_result {\n\tstruct axi_capture406 axi_debug;")
text = text.replace("rc = rom_live406_run(h->live, r->mcu_post, r->emi.mask, st);",
                    """rc = rom_live406_run(h->live, r->mcu_post, r->emi.mask, st);
			if (h->live->owner && h->live->owner->axi_debug)
				r->axi_debug = *h->live->owner->axi_debug;""")
text = text.replace("static int __init conn405_init(void)", """static char axi406_sample[43] = "axidbg=unknown/unknown";
static int axi406_show(char *buf, const struct kernel_param *kp)
{
	return sysfs_emit(buf, "%s\\n", axi406_sample);
}
static const struct kernel_param_ops axi406_ops = { .get = axi406_show };
module_param_cb(axi_debug, &axi406_ops, NULL, 0400);

static int __init conn405_init(void)""")
text = text.replace("format405(sample, sizeof(sample), &result);",
                    """format405(sample, sizeof(sample), &result);
	axi_snapshot406_format(axi406_sample, sizeof(axi406_sample), &result.axi_debug);""")
path.write_text(text, encoding="utf-8")
