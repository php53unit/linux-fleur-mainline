# Моделируем отдельную квитанцию владельца, которой нет у poll52.
from pathlib import Path

s = Path("probe293.c").read_text()
i = s.index("static int send293(")
j = s.index("#define mbox_send_message", i)
s = s[:i] + r'''
#include <linux/mailbox_controller.h>
#include "channel51.h"
static struct mbox_chan ch294;
static struct pm51 pm294;
static u64 epoch294;

static u64 lease294(struct mbox_chan *ch) { return epoch294; }
static int ready294(struct mbox_chan *ch) { return 0; }
static void stop294(struct mbox_chan *ch) {}

static int submit294(struct mbox_chan *ch, void *data)
{
	struct pmic_ipi_cmds *msg = data;

	state = msg->cmd[2];
	writes284++;
	if (!state)
		writes283++;
	return 0;
}

static int send293(bool channel, struct pmic_ipi_cmds *msg)
{
	bool lost = fault292 && msg->cmd[2];
	int rc = pm_send51(&ch294, msg);

	if (rc)
		return rc;
	if (lost && fault292 == 4)
		epoch294++;
	rc = pm_finish51(&ch294, pm294.epoch, pm294.issued, lost,
			 lost && fault292 != 2, !lost || fault292 != 3);
	sent50(&ipi50.cl, msg, rc);
	if (!rc)
		reply50(&ipi50.cl, &ack293);
	return 0;
}

''' + s[j:]
i = s.index("static int open50(")
j = s.index("#define miel_vcn18_commit44", i)
s = s[:i] + r'''static int open50(struct device *dev)
{
	opened288++;
	epoch294++;
	pm294 = (struct pm51){ .lease = lease294, .ready = ready294,
		.submit = submit294, .stop = stop294 };
	ch294.con_priv = &pm294;
	channel50 = true;
	return pm_start51(&ch294);
}

static void close50(void)
{
	pm_stop51(&ch294);
	channel50 = false;
}
''' + s[j:]
i = s.index('			/* Прямой вызов')
j = s.index('		pr_info("PROBE293', i)
s = s[:i] + '		}\n' + s[j:]
s = s.replace('test,on-timeout', 'test,receipt').replace('PROBE293', 'PROBE294')
s = s.replace('int start[2], late = 0;', 'int start[2];')
s = s.replace('late=%d', 'poisoned=%d').replace('writes284, late);', 'writes284, pm294.poisoned);')
Path("probe294.c").write_text(s)
