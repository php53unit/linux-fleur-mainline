// SPDX-License-Identifier: GPL-2.0-only
static struct task_struct *probe_task409;
static const char *phase409 = "idle";
static int error409;
static u32 detail409;
static char result409[56] = "idle:0:00000000";
module_param_string(probe409, result409, sizeof(result409), 0400);

/* Длина из halRxWaitResponse на AXI равна ёмкости буфера. Сохраняем
 * SDLen0 только внутри текущего запроса, до возврата дескриптора DMA. */
static u8 *wait_buf409;
static u32 copied409;

bool miel_in_probe409(void)
{
	return READ_ONCE(probe_task409) == current;
}

void miel_begin_rx409(u8 *buf)
{
	if (READ_ONCE(probe_task409) == current) {
		copied409 = 0;
		wait_buf409 = buf;
	}
}

bool miel_wait_rx409(const u8 *buf)
{
	return READ_ONCE(probe_task409) == current && buf && wait_buf409 == buf;
}

void miel_copied409(u32 length)
{
	if (READ_ONCE(probe_task409) == current && wait_buf409)
		copied409 = length;
}

u32 miel_end_rx409(void)
{
	if (READ_ONCE(probe_task409) != current)
		return 0;
	wait_buf409 = NULL;
	return copied409;
}

void miel_probe409(const char *stage, int rc, u32 detail)
{
	if (READ_ONCE(probe_task409) != current || error409)
		return;
	if (stage)
		phase409 = stage;
	error409 = rc;
	detail409 = detail;
}

static int finish409(int rc)
{
	/* Вызывается под блокировкой сеанса. После выхода сканирование
	 * и события восстановления уже не меняют отчёт о первом probe. */
	miel_probe409(rc ? NULL : "ready", rc, 0);
	WRITE_ONCE(probe_task409, NULL);
	scnprintf(result409, sizeof(result409), "%s:%d:%08x",
		  phase409, error409, detail409);
	pr_info("MIEL409 probe=%s\n", result409);
	return rc ? -EUCLEAN : 0;
}
