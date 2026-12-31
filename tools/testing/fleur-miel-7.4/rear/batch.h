/* SPDX-License-Identifier: GPL-2.0-only */
/* Таблица Semco проверена побайтно при сборке. Сохраняем границы вызовов
 * sensor_init, init_setting и preview_setting из драйвера Xiaomi. */
#define GROUP_MAX 64U
#define INIT_START 157U
#define PREVIEW_START (INIT_START + 1040U)
#define EXPOSURE_START (PREVIEW_START + 2615U)
#include "settings.h"

static int upload_words(void *ctx, int (*send)(void *, const u8 *, unsigned int),
			int (*valid)(void))
{
	u8 bytes[4 * GROUP_MAX];
	unsigned int i = 0;

	while (i < ARRAY_SIZE(init_regs)) {
		unsigned int end, n = 0;
		int rc = valid();

		if (rc)
			return rc;
		if (init_regs[i][0] == 0xffff) {
			unsigned int ms = init_regs[i++][1];

			if (ms != 1 && ms != 5 && ms != 3)
				return -EINVAL;
			usleep_range(ms * 1000, ms * 1000 + 400);
			continue;
		}

		if (i < INIT_START || i >= EXPOSURE_START)
			end = i + 1;
		else
			end = i < PREVIEW_START ? PREVIEW_START : EXPOSURE_START;
		while (i < end && i < ARRAY_SIZE(init_regs) && n < GROUP_MAX) {
			u16 addr = init_regs[i][0], val = init_regs[i][1];

			if (addr == 0x0100 || addr == 0xffff || (addr == 0x0600 && val))
				return -EINVAL;
			bytes[4*n] = addr >> 8;
			bytes[4*n + 1] = addr;
			bytes[4*n + 2] = val >> 8;
			bytes[4*n + 3] = val;
			n++;
			i++;
		}
		rc = send(ctx, bytes, n);
		if (rc)
			return rc;
	}
	return valid();
}
