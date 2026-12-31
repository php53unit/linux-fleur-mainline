# Сравнение границы start47 и границы публикации результата восстановления.
from pathlib import Path

p = Path("restore47.h")
s = p.read_text()
s = s.replace("static int start47(", "static int inner290(")
s = s.replace("static void restore47_work", """
static DECLARE_COMPLETION(paused290);
static DECLARE_COMPLETION(resume290);
static struct restore47 *target290;
static DEFINE_MUTEX(gate290);
static bool extended290;
static struct restore47 *active290;

static void restore47_work""")
s = s.replace("r->rail = NULL;", """r->rail = NULL;
		/* Тестовая точка после put, до фиксации результата. */
		if (r == target290) {
			complete(&paused290);
			if (!wait_for_completion_timeout(&resume290, 5 * HZ))
				ret = -ETIMEDOUT;
		}""")
s = s.replace("r->result = 0;\n	}", """r->result = 0;
	}
	if (extended290) {
		guard(mutex)(&gate290);
		if (active290 == r && !r->blocked && !r->rail && !r->result)
			active290 = NULL;
	}""")
# Не держим mutex в ожидании работника. Блокировка сохраняется при отказе.
p.write_text(s + """
static int start47(struct device *dev, struct restore47 *r)
{
	int rc;

	{
		guard(mutex)(&gate290);
		if (active290)
			return -EBUSY;
		active290 = r;
	}
	rc = inner290(dev, r);

	if (!extended290) {
		guard(mutex)(&gate290);
		active290 = NULL;
	}
	return rc;
}
""")
s = Path("probe288.c").read_text()
i = s.index("	for (scenario288")
j = s.index("	regulator_unregister(rdev);", i)
s = s[:i] + r'''	for (int pass = 0; pass < 2; pass++) {
		struct restore47 a = {}, b = {};
		int first, peer, after, pending;

		mutex_init(&a.lock);
		mutex_init(&b.lock);
		INIT_DELAYED_WORK_ONSTACK(&a.work, restore47_work);
		INIT_DELAYED_WORK_ONSTACK(&b.work, restore47_work);
		reinit_completion(&paused290);
		reinit_completion(&resume290);
		extended290 = pass;
		target290 = &a;
		opened288 = writes284 = checks = state = 0;
		first = start47(dev, &a);
		if (!wait_for_completion_timeout(&paused290, 3 * HZ)) {
			complete(&resume290);
			flush_delayed_work(&a.work);
			destroy_delayed_work_on_stack(&a.work);
			destroy_delayed_work_on_stack(&b.work);
			break;
		}
		pending = a.result;
		peer = start47(dev, &b);
		complete(&resume290);
		flush_delayed_work(&a.work);
		flush_delayed_work(&b.work);
		after = start47(dev, &b);
		flush_delayed_work(&b.work);
		pr_info("PROBE290 gate=%d first=%d pending=%d peer=%d done=%d after=%d opens=%d writes=%d users=%u active=%d\n",
			pass, first, pending, peer, a.result, after, opened288,
			writes284, READ_ONCE(rdev->use_count), !!active290);
		destroy_delayed_work_on_stack(&a.work);
		destroy_delayed_work_on_stack(&b.work);
	}
''' + s[j:]
Path("probe290.c").write_text(s)
