# В отличие от v300 обработчик уже исполняется при входе в shutdown.
from pathlib import Path

s = Path(__file__).with_name("probe300.c").read_text()
s = s.replace("static u32 msg300[2];", """
static DECLARE_COMPLETION(entered301);
static DECLARE_COMPLETION(resume301);
static int at_close301;
static u32 msg300[2];""")
s = s.replace("	fired300++;", """	complete(&entered301);
	if (!wait_for_completion_timeout(&resume301, 5 * HZ))
		return;
	fired300++;""")
s = s.replace("	if (drain300)\n		cancel_delayed_work_sync(&late300);", """
	if (drain300) {
		/* Даём работнику закончить до освобождения клиента A. */
		complete(&resume301);
		cancel_delayed_work_sync(&late300);
	} else {
		cancel_delayed_work(&late300);
	}""")
i = s.index("	/* Время")
j = s.index("	return 0;", i)
s = s[:i] + """	if (msg == &msg300[0])
		schedule_delayed_work(&late300, 0);
""" + s[j:]
s = s.replace("	channel300 = ch;", """	reinit_completion(&entered301);
	reinit_completion(&resume301);
	channel300 = ch;""")
s = s.replace("	rc = mbox_send_message(ch, &msg300[0]);", """	rc = mbox_send_message(ch, &msg300[0]);
	if (rc >= 0 && !wait_for_completion_timeout(&entered301, 3 * HZ))
		rc = -ETIMEDOUT;""")
s = s.replace("	rc = mbox_bind_client(ch, &b);", """	at_close301 = old_calls;
	rc = mbox_bind_client(ch, &b);""")
s = s.replace("		flush_delayed_work(&late300);", """		complete(&resume301);
		flush_delayed_work(&late300);""")
s = s.replace("out:\n	cancel_delayed_work_sync", "out:\n	complete(&resume301);\n	cancel_delayed_work_sync")
s = s.replace("PROBE300 drain=%d", "PROBE301 sync=%d at_close=%d")
s = s.replace("drain, fired300,", "drain, at_close301, fired300,")
Path("probe301.c").write_text(s.replace("fleur-virt300", "fleur-virt301"))
