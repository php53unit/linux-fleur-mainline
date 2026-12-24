# Для пробы используем change50 без правок. Канал и запись остаются моделью.
cp "$archive/slot-b-v53-wifi/src/sspm/ipi50.h" .
echo '8d7278da9866a902d0a41b104dd55f5fdee510ef779929262683239ec2dfe617  ipi50.h' | sha256sum -c -
sed -n '/^struct exchange50 {/,/^};/p; /^static int change50(/,/^}/p' ipi50.h >change284.inc
python3 - <<'PY'
from pathlib import Path
p = Path("probe281.c")
s = p.read_text()
i = s.index("static int start281(")
j = s.index("static const struct regulator_ops")
p.write_text(s[:i] + """
static int change50(bool on);
static bool cleanup284;
static int writes284;

static int start281(struct regulator_dev *rdev)
{
	int rc;

	starts++;
	rc = change50(true);
	if (!rc)
		acknowledge283();
	return rc;
}

static int stop281(struct regulator_dev *rdev)
{
	/* После фиксации результата освобождаем только ссылку стенда. */
	if (cleanup284)
		return 0;
	stops++;
	return change50(false);
}

""" + s[j:])
s = Path("probe283.c").read_text().replace("static struct {", "static struct owner46 {")
s = s.replace("static int open50", """
#include <linux/mailbox_client.h>
#include <linux/delay.h>
static struct exchange50 ipi50;
static bool channel50;
struct miel_supply { struct { int vcn18; } request; };
static int miel_pwrap_snapshot(struct miel_supply *s) { return -EIO; }
static int profile49(void) { return 0; }
static int write50(bool on)
{
	writes284++;
	if (!on)
		writes283++;
	state = on;
	return 0;
}
#include "change284.inc"

static int open50""")
s = s.replace(".backend = true", ".backend = false")
s = s.replace("return -EACCES;", "channel50 = true; return 0;")
s = s.replace("close50(void) {}", "close50(void) { channel50 = false; }")
s = s.replace("writes283 = checks", "writes284 = writes283 = checks")
s = s.replace("destroy_delayed_work_on_stack(&r.work);", """if (r.rail) {
			int retry = start47(dev, &r);

			pr_info("PROBE284 retry=%d closed=%d blocked=%d\\n",
				retry, !channel50, r.blocked);
			flush_delayed_work(&r.work);
		}
		destroy_delayed_work_on_stack(&r.work);""")
i = s.index('		pr_info("PROBE283')
j = s.index('\n	}', i)
s = s[:i] + r'''		pr_info("PROBE284 inject=%d start=%d restore=%d held=%d retained=%d writes=%d state=%d\n",
			inject, rc, r.result, owner46.held, !!r.rail, writes284, state);
		if (r.rail) {
			/* Только для выгрузки модели, без повторной команды PMIC. */
			cleanup284 = true;
			rc = regulator_disable(r.rail);
			cleanup284 = false;
			if (rc)
				return rc;
			regulator_put(r.rail);
		}''' + s[j:]
Path("probe284.c").write_text(s)
PY
