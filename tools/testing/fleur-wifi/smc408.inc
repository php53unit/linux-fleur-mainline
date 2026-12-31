// SPDX-License-Identifier: GPL-2.0-only
/* Только первое включение из нулевого состояния. Снимок 29 нужен из-за
 * общей памяти GPS, 31 служит независимым контролем канала READ. */
static const u32 ids408[] = { 27, 18, 29, 31 };
static u32 expected408[4][4] = { [3][1] = 0x3ffff };
static unsigned int attempts408, verified408;
static int error408;
static char result408[48] = "0:0:idle";
module_param_string(smc408, result408, sizeof(result408), 0400);

#ifdef VIRT407
#include "virt408.inc"
#else
static unsigned long read408(unsigned int r, unsigned int i)
{
	struct arm_smccc_res res;

	arm_smccc_smc(0xc2000261, 0x100 * (i + 1) + ids408[r] * 4,
		      0, 0, 0, 0, 0, 0, &res);
	return res.a0;
}

static unsigned long set408(const struct miel_packet *p)
{
	struct arm_smccc_res res;

	arm_smccc_smc(0xc200050b, MTK_EMIMPU_SET, p->start, p->end, p->apc,
		      0, 0, 0, &res);
	return res.a0;
}
#endif

static int state408(int rc, const char *stage)
{
	scnprintf(result408, sizeof(result408), "%u:%u:%s", attempts408, verified408, stage);
	if (rc && !error408)
		error408 = rc;
	return rc;
}

static int snapshot408(void)
{
	struct miel_wmt_regions pools;
	unsigned int r, i, pass;
	int rc;

#ifndef VIRT407
	if (arm_smccc_1_1_get_conduit() != SMCCC_CONDUIT_SMC)
		return state408(-ENODEV, "conduit");
#endif
	for (pass = 0; pass < 2; pass++) {
		for (r = 0; r < ARRAY_SIZE(ids408); r++) {
			for (i = 0; i < 4; i++) {
				if (read408(r, i) != expected408[r][i]) {
					if (r == 3)
						return state408(-EIO, "control");
					if (r == 2)
						return state408(-EBUSY, "gps");
					if (!attempts408)
						return state408(-EACCES, "initial");
					return state408(-ESTALE, "mismatch");
				}
			}
		}
	}
	rc = miel_stage_pools(&pools);
	return rc ? state408(rc, "lease") : 0;
}

/* Вызывается после сверки пакета с актуальными границами, правами
 * и порядком групп. Физические номера страниц в SET абсолютные,
 * а SA и EA в READ отсчитываются от 0x40000000. */
static int transfer408(const struct miel_packet *tx)
{
	unsigned int n = groups407, g = 1 - n % 2;
	u32 *words;
	unsigned long rc;
	int ret;

	if (error408)
		return error408;
	ret = snapshot408();
	if (ret)
		return ret;
	/* Второе обращение из AXI сверяет профиль без повторной настройки. */
	if (n >= 4)
		return lock407 && verified408 == 4 ? 0 : -ENODATA;
	if (n != attempts408 || n != verified408)
		return state408(-EPERM, "order");
	attempts408++;
	rc = set408(tx);
	if (rc)
		return state408(rc == (unsigned long)-4 ? -EACCES : -EIO, "set");
	words = expected408[n / 2];
	words[0] = (tx->start & 0xffffff) - 0x4000;
	words[1] = (tx->end & 0xffffff) - 0x4000;
	words[2 + g] = tx->apc & 0xffffff;
	ret = snapshot408();
	if (ret)
		return ret;
	verified408++;
	if (n != 3)
		return state408(0, "partial");

	/* Повторяем ровно тот же запрос 18/0 с lock, не меняя ни одного
	 * права. В проверенном ATF только флаг региона даёт x0 == -4.
	 * Любой иной ответ, даже успех, не подтверждает блокировку. */
	attempts408++;
	rc = set408(tx);
	ret = snapshot408();
	if (ret)
		return ret;
	if (rc != (unsigned long)-4)
		return state408(-ENODATA, "unproven");
	lock407 = true;
	return state408(0, "reject4");
}
