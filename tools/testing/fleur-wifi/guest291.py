# Строим вариант из v288. Глобальное состояние не хранит адрес сеанса.
from pathlib import Path

p = Path("restore47.h")
s = p.read_text().replace("struct restore47 {", """struct restore47 {
	u64 generation;
	bool delegated;""")
s = s.replace("static void restore47_work", """
static DEFINE_MUTEX(gate291);
static u64 serial291, active291;
static bool blocked291;

static void finish291(u64 generation, bool failed)
{
	guard(mutex)(&gate291);
	if (generation && active291 == generation) {
		blocked291 = failed;
		active291 = 0;
	}
}

static void restore47_work""")
s = s.replace("r->result = 0;\n	}", """r->result = 0;
	}
	finish291(r->generation, r->blocked || r->rail || r->result);""")
s = s.replace("r->result = -EINPROGRESS;", "r->delegated = true;\n	r->result = -EINPROGRESS;")
i = s.index("static int start47(")
j = s.index("	guard(mutex)(&r->lock);", i)
k = s.index("	{\n		guard(mutex)(&lock46);", j)
prefix = s[j:k]
s = s[:i] + s[i:j].replace("start47(", "inner291(") + s[k:]
p.write_text(s + """
static int start47(struct device *dev, struct restore47 *r)
{
	int rc;

""" + prefix + """	{
		guard(mutex)(&gate291);
		if (blocked291 || serial291 == U64_MAX)
			return -EUCLEAN;
		if (active291)
			return -EBUSY;
		r->generation = active291 = ++serial291;
	}
	r->delegated = false;
	rc = inner291(dev, r);
	if (r->generation == 2)
		finish291(1, true);
	/* Сеанс с работником завершает сам работник. Ранний отказ
	 * без голоса не должен навсегда занять общий канал. */
	if (!r->delegated)
		finish291(r->generation, r->blocked || r->rail);
	return rc;
}
""")
s = Path("probe288.c").read_text()
i = s.index("	for (scenario288")
j = s.index("	regulator_unregister(rdev);", i)
s = s[:i] + r'''	for (int pass = 0; pass < 4; pass++) {
		struct restore47 r = {};
		int rc;


		mutex_init(&r.lock);
		INIT_DELAYED_WORK_ONSTACK(&r.work, restore47_work);
		opened288 = writes284 = checks = 0;
		state = pass == 0;
		inject = pass == 2 ? 2 : 0;
		rc = start47(dev, &r);

		flush_delayed_work(&r.work);
		destroy_delayed_work_on_stack(&r.work);
		pr_info("PROBE291 case=%d gen=%llu rc=%d delegated=%d active=%llu blocked=%d opens=%d writes=%d users=%u\n",
			pass, r.generation, rc, r.delegated, active291, blocked291,
			opened288, writes284, READ_ONCE(rdev->use_count));
	}
''' + s[j:]
Path("probe291.c").write_text(s)
