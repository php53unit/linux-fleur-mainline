"""Гость virt повторяет запрос региона 18 из отдельного рабочего потока."""
from pathlib import Path

p = Path("emi/miel-emi.c")
s = p.read_text()
hook = "static int exchange264("
s = s.replace(hook, r"""#include <linux/workqueue.h>
#include <linux/completion.h>

static DECLARE_COMPLETION(contended315);
static struct emimpu_region_t *request315;

static void retry315(struct work_struct *work)
{
	/* Подтверждаем конкуренцию до того, как первый поток отпустит мьютекс. */
	if (mutex_trylock(&guard314)) {
		mutex_unlock(&guard314);
		return;
	}
	complete(&contended315);
	mtk_emimpu_set_protection(request315);
}
static DECLARE_WORK(worker315, retry315);

""" + hook)
s = s.replace("bool failed;", "bool failed, owner;")
s = s.replace("failed = bus264.failed;", r"""failed = bus264.failed;
	owner = !failed && r && r->rg_num == 18;
	if (owner)
		request315 = r;""")
# Ждём только подтверждения конфликта. Полное завершение возможно после unlock.
s = s.replace("if (received264 == 4)\n\t\trx->apc ^= BIT(31);", r"""if (received264 == 4) {
		rx->apc ^= BIT(31);
		if (schedule_work(&worker315) &&
		    wait_for_completion_timeout(&contended315, 5 * HZ))
			pr_info("MIEL19 V315 contended=1\n");
	}""")
s = s.replace("mutex_unlock(&guard314);\n\treturn ret;", """mutex_unlock(&guard314);
	/* Запрос принадлежит вызывающему коду до возврата из этой функции. */
	if (owner) {
		flush_work(&worker315);
		request315 = NULL;
	}
	return ret;""")
p.write_text(s)

p = Path("expected.txt")
line = "MIEL19 V313 region=18 rc=-5 count=4 failed=1 locked=0"
p.write_text(p.read_text().replace(line, "MIEL19 V315 contended=1\n" + line +
                                  "\n" + line.replace("rc=-5", "rc=-13")))
