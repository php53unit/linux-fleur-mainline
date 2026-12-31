// SPDX-License-Identifier: GPL-2.0-only
/* Один сеанс под исключительным владением обоими резервами WMT. */
#include <linux/arm-smccc.h>
#include <linux/mutex.h>
#include <linux/of.h>

#define CONTROL318 0xc200050bU
#define READ318 0xc2000261U
#include "native318.h"

#ifndef VIRT318
static unsigned long call318(u32 fid, u32 a, u32 b, u32 c, u32 d)
{
	struct arm_smccc_res res;

	arm_smccc_smc(fid, a, b, c, d, 0, 0, 0, &res);
	return res.a0;
}
#endif

static int verify318(struct session318 *s)
{
	static const u32 offsets[2][4] = {
		{ 0x16c, 0x26c, 0x36c, 0x46c },
		{ 0x148, 0x248, 0x348, 0x448 },
	};
	unsigned int pass, r, i;
	unsigned long value;

	for (pass = 0; pass < 2; pass++) {
		for (r = 0; r < 2; r++) {
			bool zero = true, echo = true;

			for (i = 0; i < 4; i++) {
				value = call318(READ318, offsets[r][i], 0, 0, 0);
				if (value >= U32_MAX ||
				    value != s->expected.field[r][i])
					return -EIO;
				zero &= value == 0;
				echo &= value == 2;
			}
			if (zero || echo)
				return -ENODATA;
		}
	}
	return 0;
}

static int transfer318(struct session318 *s, const struct miel_packet *p,
		       struct miel_packet *reply)
{
	unsigned int n = s->step, r = n / 2, g = 1 - n % 2;
	const struct reserved_mem *pool;
	u32 id, start, end, rights;
	int ret;

	if (s->failed || n >= 4 || !s->validate || !s->mem)
		return -EACCES;
#ifndef VIRT318
	if (!of_machine_is_compatible("xiaomi,miel") ||
	    !of_machine_is_compatible("mediatek,mt6781") ||
	    of_machine_is_compatible("linux,dummy-virt") ||
	    arm_smccc_1_1_get_conduit() != SMCCC_CONDUIT_SMC)
		return -ENODEV;
#endif
	ret = s->validate(s, n);
	if (ret)
		return ret < 0 ? ret : -EIO;
	id = r ? 18 : 27;
	pool = r ? s->mem->wifi : s->mem->conn;
	if (!pool || miel_range(s->mem, id, pool->base, pool->base + pool->size - 1))
		return -ERANGE;
	start = pool->base >> 16;
	end = (pool->base + pool->size - 1) >> 16;
	rights = g ? 0xb6db6d : 0xb6da28;
	if (n == 3)
		rights |= BIT(31);
	if (p->start != (id << 24 | start) || p->end != (g << 24 | end) ||
	    p->apc != rights)
		return -EPERM;
	ret = verify318(s);
	if (ret)
		return ret < 0 ? ret : -EIO;
	/* За два прохода чтения владелец или поколение могли измениться. */
	ret = s->validate(s, n);
	if (ret)
		return ret < 0 ? ret : -EIO;
	/* Даже нулевой статус SET требует отдельного чтения обоих регионов. */
	if (call318(CONTROL318, MTK_EMIMPU_SET, p->start, p->end, rights))
		return -EIO;
	s->expected.field[r][0] = start - 0x4000;
	s->expected.field[r][1] = end - 0x4000;
	/* ATF хранит запрос блокировки отдельно от 24 бит прав. */
	s->expected.field[r][2 + g] = rights & 0xffffff;
	ret = verify318(s);
	if (ret)
		return ret < 0 ? ret : -EIO;
	ret = s->validate(s, n + 1);
	if (ret)
		return ret < 0 ? ret : -EIO;
	reply->start = (id << 24) | (s->expected.field[r][0] + 0x4000);
	reply->end = (g << 24) | (s->expected.field[r][1] + 0x4000);
	reply->apc = s->expected.field[r][2 + g];
	/* Возвращаем логический результат только после независимой проверки шага 4. */
	if (n == 3)
		reply->apc |= BIT(31);
	s->step++;
	return 0;
}

static int exchange318(struct session318 *s, const struct miel_packet *p,
		       struct miel_packet *reply)
{
	int ret;

	mutex_lock(&s->guard);
	ret = transfer318(s, p, reply);
	if (ret)
		s->failed = true;
	mutex_unlock(&s->guard);
	return ret;
}
