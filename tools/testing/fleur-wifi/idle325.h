// SPDX-License-Identifier: GPL-2.0-only
/* Изолируем исходную функцию WMT от питания, очередей и аппаратных команд. */
typedef int INT32;
typedef unsigned int UINT32;
typedef struct { UINT32 au4OpData[1]; } op325, *P_WMT_OP;
enum {
	WMTDRV_TYPE_GPS, WMTDRV_TYPE_WIFI, WMTDRV_TYPE_WMT, WMTDRV_TYPE_GPSL5,
	WMTDRV_TYPE_ANT, WMTDRV_TYPE_LPBK, WMTDRV_TYPE_COREDUMP, WMTDRV_TYPE_MAX
};
enum { DRV_STS_POWER_OFF, DRV_STS_FUNC_ON, DRV_STS_MAX };
static struct {
	unsigned int eDrvStatus[WMTDRV_TYPE_MAX];
	void *p_ic_ops;
} gMtkWmtCtx;
static unsigned int calls325, assertions325;

static int fail325(void *ops, void *conf)
{
	calls325++;
	return -ETIMEDOUT;
}

static struct ops325 {
	int (*func_off)(void *, void *);
} stub325 = { fail325 }, *gpWmtFuncOps[WMTDRV_TYPE_MAX];

#define WMT_ERR_FUNC(...) do {} while (0)
#define WMT_WARN_FUNC(...) do {} while (0)
#define osal_assert(x) (assertions325++)
#define wmt_conf_get_cfg() NULL
#define opfunc_try_pwr_off(x) do {} while (0)
#define wmt_core_dump_func_state(x) do {} while (0)
#define wmt_lib_get_current_op(x) (&dummy325)
#define wmt_lib_put_worker_op(x) 0
#define MTK_WCN_BOOL_FALSE 0
#define WMT_OPID_WLAN_REMOVE 0
static atomic_t g_wifi_on_off_ready;
static struct { struct { int opId; } op; } dummy325;
#define P_OSAL_OP typeof(&dummy325)
#include "off325.inc"
#undef P_OSAL_OP
#undef WMT_ERR_FUNC
#undef WMT_WARN_FUNC
#undef osal_assert
#undef wmt_conf_get_cfg
#undef opfunc_try_pwr_off
#undef wmt_core_dump_func_state
#undef wmt_lib_get_current_op
#undef wmt_lib_put_worker_op
#undef MTK_WCN_BOOL_FALSE
#undef WMT_OPID_WLAN_REMOVE

/* Требуем актуальные независимые свидетельства, а не только статусы WMT. */
struct idle325 {
	bool l1, l5, tx, rx, drained, fresh;
};

static bool quiet325(struct idle325 e)
{
	return e.l1 && e.l5 && e.tx && e.rx && e.drained && e.fresh;
}

/* Потеря подтверждения после резерва закрывает сеанс до новой проверки. */
static bool before_clear325(struct gate324 *gate, struct idle325 e)
{
	bool allowed;

	spin_lock(&gate->lock);
	allowed = gate->phase == CLEAR324 && !gate->pending && !gate->active &&
		  gate->idle_known && quiet325(e);
	if (!allowed)
		gate->phase = STOP324;
	spin_unlock(&gate->lock);
	return allowed;
}

static int enter325(struct gate324 *gate, struct idle325 e)
{
	gate->idle_known = quiet325(e);
	return reserve324(gate);
}

static int check325(void)
{
	const unsigned int paths[] = { WMTDRV_TYPE_GPS, WMTDRV_TYPE_GPSL5 };
	unsigned int i, admitted = 0;
	struct gate324 gate = {};

	spin_lock_init(&gate.lock);
	for (i = 0; i < ARRAY_SIZE(paths); i++) {
		op325 op = { .au4OpData = { paths[i] } };

		calls325 = assertions325 = 0;
		gpWmtFuncOps[paths[i]] = &stub325;
		gMtkWmtCtx.eDrvStatus[paths[i]] = DRV_STS_FUNC_ON;
		if (opfunc_func_off(&op) != -ETIMEDOUT || assertions325 != 1 ||
		    gMtkWmtCtx.eDrvStatus[paths[i]] != DRV_STS_POWER_OFF ||
		    opfunc_func_off(&op) || calls325 != 1)
			return -EINVAL;
	}
	for (i = 0; i < 256; i++) {
		struct idle325 e = { i & 1, i & 2, i & 4, i & 8, i & 16, i & 32 };

		gate.phase = OPEN324;
		gate.pending = i & 64;
		gate.active = i & 128;
		if (!enter325(&gate, e)) {
			if (i != 63 || !before_clear325(&gate, e))
				return -EINVAL;
			admitted++;
		}
	}
	for (i = 0; i < 6; i++) {
		struct idle325 ok = { true, true, true, true, true, true };
		struct idle325 late = ok;
		bool *fields[] = { &late.l1, &late.l5, &late.tx, &late.rx,
				   &late.drained, &late.fresh };

		gate.phase = OPEN324;
		gate.pending = gate.active = 0;
		*fields[i] = false;
		if (enter325(&gate, ok) || before_clear325(&gate, late) ||
		    gate.phase != STOP324 || before_clear325(&gate, ok))
			return -EINVAL;
	}
	if (admitted != 1)
		return -EINVAL;
	pr_info("MIEL19 V325 off_error=2 retry_without_command=2 admitted=1/256 late_loss=6\n");
	return 0;
}
