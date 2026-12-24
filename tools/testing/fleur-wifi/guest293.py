# ipi50.h уже проверен по SHA-256 на шаге guest284.sh.
from pathlib import Path

ipi = Path("ipi50.h").read_text()
events = ipi[ipi.index("static void event50("):ipi.index("static int open50(")]
write = ipi[ipi.index("static int write50("):ipi.index("static int change50(")]
s = Path("probe292.c").read_text()
inc = Path("change284.inc")
body = inc.read_text()
s = s.replace("static struct exchange50 ipi50;", body[:body.index("static int change50(")] + "static struct exchange50 ipi50;")
inc.write_text(body[body.index("static int change50("):])
i = s.index("static int write50(")
j = s.index('#include "change284.inc"', i)
s = s[:i] + events + r'''
#define MAIN_PMIC_WRITE_REGISTER 0x201
struct pmic_ipi_cmds { u32 cmd[5]; };
static u32 ack293;
static int send293(bool channel, struct pmic_ipi_cmds *msg)
{
	bool on = msg->cmd[2];

	if (!channel || msg->cmd[0] != 0x201 || msg->cmd[1] != 0x1c58 ||
	    msg->cmd[2] > 1 || msg->cmd[3] != 1 || msg->cmd[4])
		return -EINVAL;
	writes284++;
	if (!on)
		writes283++;
	sent50(&ipi50.cl, msg, 0);
	if (!on || fault292 != 1)
		state = on;
	if (!on || !fault292)
		reply50(&ipi50.cl, &ack293);
	return 0;
}

#define mbox_send_message send293
''' + write + '#undef mbox_send_message\n' + s[j:]
s = s.replace('test,off-timeout', 'test,on-timeout')
s = s.replace('		int start[2];', '''		int start[2], late = 0;

		spin_lock_init(&ipi50.lock);
		init_completion(&ipi50.done);''')
s = s.replace('			flush_delayed_work(&r->work);', '''			flush_delayed_work(&r->work);
			/* Прямой вызов на живом объекте модели после закрытия. */
			if (!n && fault292 && !channel50) {
				reply50(&ipi50.cl, &ack293);
				late = ipi50.error;
			}''')
s = s.replace("retry=%d opens=%d off=%d", "retry=%d opens=%d off=%d sends=%d late=%d")
s = s.replace("start[1], opened288, writes283);", "start[1], opened288, writes283, writes284, late);")
Path("probe293.c").write_text(s.replace("PROBE292", "PROBE293"))
