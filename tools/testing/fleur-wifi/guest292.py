# В каждом госте только один исход отключения. Блокировку не сбрасываем.
from pathlib import Path

p = Path("restore47.h")
s = p.read_text().replace("	if (r->generation == 2)\n		finish291(1, true);", "")
p.write_text(s)
s = Path("probe291.c").read_text()
s = s.replace("static int write50(bool on)", """static u32 fault292;
static int write50(bool on)""")
s = s.replace("	state = on;", """	if (!on && fault292) {
		if (fault292 == 2)
			state = 0;
		return -ETIMEDOUT;
	}
	state = on;""")
i = s.index("	for (int pass")
j = s.index("	regulator_unregister(rdev);", i)
s = s[:i] + r'''	{
		/* Владелец ссылки живёт дольше работника и его инициатора. */
		static struct restore47 session[2];
		int start[2];

		of_property_read_u32(of_chosen, "test,off-timeout", &fault292);
		for (int n = 0; n < 2; n++) {
			struct restore47 *r = &session[n];

			mutex_init(&r->lock);
			INIT_DELAYED_WORK(&r->work, restore47_work);
			start[n] = start47(dev, r);
			flush_delayed_work(&r->work);
		}
		pr_info("PROBE292 fault=%u start=%d result=%d retained=%d users=%u state=%d held=%d blocked=%d closed=%d retry=%d opens=%d off=%d\n",
			fault292, start[0], session[0].result, !!session[0].rail,
			READ_ONCE(rdev->use_count), state, owner46.held, blocked291,
			!channel50, start[1], opened288, writes283);
		/* После замера освобождаем ресурсы виртуального регулятора.
		 * cleanup284 исключает повторный вызов change50. */
		for (int n = 0; n < 2; n++) {
			struct restore47 *r = &session[n];
			int ret;

			if (!r->rail)
				continue;
			cleanup284 = true;
			ret = regulator_disable(r->rail);
			cleanup284 = false;
			if (ret)
				return ret;
			regulator_put(r->rail);
			r->rail = NULL;
		}
		pr_info("PROBE292 teardown_users=%u off=%d\n",
			READ_ONCE(rdev->use_count), writes283);
	}
''' + s[j:]
Path("probe292.c").write_text(s)
