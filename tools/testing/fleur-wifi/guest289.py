# Только гостевая копия v288. Второй клиент имеет собственный mutex сеанса.
from pathlib import Path

p = Path("restore47.h")
s = p.read_text()
start = "static int start47(struct device *dev, struct restore47 *r)"
assert s.count(start) == 1 and s.count("WRITE_ONCE(reader288, NULL);") == 1
s = s.replace(start, """static void overlap289(struct device *dev);
static bool competing289, serialize289;
static DEFINE_MUTEX(gate289);

static int inner289(struct device *dev, struct restore47 *r)""")
s = s.replace("WRITE_ONCE(reader288, NULL);", """if (!competing289 && !IS_ERR(v))
		overlap289(dev);
	WRITE_ONCE(reader288, NULL);""")
p.write_text(s + r'''
static int start47(struct device *dev, struct restore47 *r)
{
	int rc;

	if (!serialize289)
		return inner289(dev, r);
	/* Отдельная блокировка: lock46 используется внутри callback. */
	if (!mutex_trylock(&gate289))
		return -EBUSY;
	rc = inner289(dev, r);
	mutex_unlock(&gate289);
	return rc;
}

static int peer_rc289;
static bool distinct289;
static struct device *dev289;

static void peer289(struct work_struct *work)
{
	struct restore47 peer = {};

	distinct289 = current != READ_ONCE(reader288);
	mutex_init(&peer.lock);
	INIT_DELAYED_WORK_ONSTACK(&peer.work, restore47_work);
	peer_rc289 = start47(dev289, &peer);
	flush_delayed_work(&peer.work);
	destroy_delayed_work_on_stack(&peer.work);
}

static void overlap289(struct device *dev)
{
	struct work_struct work;

	/* Первый дескриптор уже получен. В этот момент ядро вышло
	 * из regulator_get_exclusive и не держит его блокировки. */
	dev289 = dev;
	competing289 = true;
	INIT_WORK_ONSTACK(&work, peer289);
	schedule_work(&work);
	flush_work(&work);
	destroy_work_on_stack(&work);
	competing289 = false;
}
''')
s = Path("probe288.c").read_text()
s = s.replace("for (scenario288 = 0; scenario288 < 5; scenario288++)",
              "for (int pass = 0; pass < 2; pass++)")
s = s.replace("rc = start47(dev, &r);", """serialize289 = pass;
		distinct289 = false;
		peer_rc289 = 0;
		rc = start47(dev, &r);""")
i = s.index("		if (r.blocked)")
j = s.index("		if (r.rail)", i)
s = s[:i] + r'''		destroy_delayed_work_on_stack(&r.work);
		pr_info("PROBE289 gate=%d distinct=%d peer=%d reads=%d start=%d retained=%d writes=%d final=%d users=%u\n",
			serialize289, distinct289, peer_rc289, reads288, rc, !!r.rail, writes284,
			state, READ_ONCE(rdev->use_count));
''' + s[j:]
Path("probe289.c").write_text(s)
