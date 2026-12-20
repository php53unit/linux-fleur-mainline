# Проверяем исходный клиент через ядро Mailbox на стенде v297.
from pathlib import Path

ipi = Path("ipi50.h").read_text()
s = Path(__file__).with_name("probe297.c").read_text()
i = s.index("static int calls")
j = s.index("static const struct mbox_chan_ops")
s = s[:i] + """
#define MAIN_PMIC_WRITE_REGISTER 0x201
struct pmic_ipi_cmds { u32 cmd[5]; };
""" + ipi[ipi.index("struct exchange50 {"):ipi.index("static struct task_struct")] + ipi[
    ipi.index("static void event50("):ipi.index("static int open50(")
] + ipi[ipi.index("static int write50("):ipi.index("static int change50(")] + r'''
static int mode, driver, sent;
static bool stale298;
static u64 lease297(struct mbox_chan *ch) { return 1; }
static int ready297(struct mbox_chan *ch)
{
	return stale298 ? -ESTALE : 0;
}

static void complete298(struct work_struct *work)
{
	u32 ack = 0;
	int rc;

	/* send_data вызывается под lock канала. Дожидаемся публикации
	 * active_req в ядре перед имитацией завершения контроллером. */
	scoped_guard(spinlock_irqsave, &channel50->lock) {
		if (!channel50->active_req)
			return;
	}
	rc = pm_finish51(channel50, 1, sent, false, false, true);
	mbox_chan_txdone(channel50, rc);
	if (!rc)
		mbox_chan_received_data(channel50, &ack);
}

static DECLARE_WORK(reply298, complete298);
static void stop297(struct mbox_chan *ch) { cancel_work_sync(&reply298); }
static int submit297(struct mbox_chan *ch, void *msg)
{
	sent++;
	if (mode != 2 || sent == 1)
		schedule_work(&reply298);
	return 0;
}

static int send297(struct mbox_chan *ch, void *msg)
{
	driver = pm_send51(ch, msg);
	return driver;
}

''' + s[j:]
i = s.index("static int run297(")
j = s.index("static int test297(", i)
s = s[:i] + r'''static int run298(struct mbox_chan *ch, struct device *dev)
{
	static struct pm51 pm;
	int rc;

	pm = (struct pm51){ .lease = lease297, .ready = ready297,
		.submit = submit297, .stop = stop297 };
	ipi50 = (struct exchange50){ .cl = { .dev = dev,
		.tx_done = sent50, .rx_callback = reply50 } };
	spin_lock_init(&ipi50.lock);
	init_completion(&ipi50.done);
	sent = 0;
	stale298 = false;
	channel50 = ch;
	ch->con_priv = &pm;
	rc = mbox_bind_client(ch, &ipi50.cl);
	if (rc)
		return rc;
	rc = write50(true);
	flush_work(&reply298);
	if (!rc) {
		int off;

		stale298 = mode == 1;
		off = write50(false);

		flush_work(&reply298);
		pr_info("PROBE298 case=%d off=%d driver=%d sent=%d queued=%u active=%d pending=%d tx=%d rx=%d\n",
			mode, off, driver, sent, ch->msg_count, !!ch->active_req,
			pm.pending, ipi50.tx, ipi50.rx);
	}
	mbox_free_channel(ch);
	return rc;
}

''' + s[j:]
s = s.replace('	struct mbox_client cl = { .dev = &pdev->dev, .tx_done = done297 };', '')
i = s.index("	rc = run297(")
j = s.index("	mbox_controller_unregister", i)
s = s[:i] + """	for (mode = 0; mode < 3 && !rc; mode++)
		rc = run298(&ch, &pdev->dev);
""" + s[j:]
Path("probe298.c").write_text(s)
