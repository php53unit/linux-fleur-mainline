// SPDX-License-Identifier: GPL-2.0-only
/* Сравниваем только гипотезы для кодов 0 и 5 из профиля MT6781. */
static unsigned int candidates322(u32 conn, u32 gps, u32 observed)
{
	unsigned int mask = 0;

	if (conn == observed)
		mask |= BIT(0);
	if (gps == observed)
		mask |= BIT(1);
	if ((conn == 5 || gps == 5 ? 5 : 0) == observed)
		mask |= BIT(2);
	return mask;
}

static int check322(void)
{
	unsigned int page, d, equal = 0, ambiguous = 0, reverse = 0;
	struct image318 view[2];
	unsigned int state, region, word;

	/* При совпадении прав даже идеальное наблюдение не различает правила. */
	for (page = 0; page < 16; page++) {
		for (d = 0; d < 16; d++) {
			u32 conn = (groups264[d < 8 ? 1 : 0].apc >> (3 * (d % 8))) & 7;
			u32 gps = d == 0 || d == 2 ? 0 : 5;

			if (candidates322(conn, gps, gps) != 7)
				return -EINVAL;
			equal++;
			if (gps != 0)
				continue;
			/* Гипотетический запрет при первом частичном обновлении 27. */
			if (candidates322(5, gps, 5) != (BIT(0) | BIT(2)))
				return -EINVAL;
			ambiguous++;
			/* Обратное сочетание прав существует только в модели. */
			if (candidates322(conn, 5, 5) != (BIT(1) | BIT(2)))
				return -EINVAL;
			reverse++;
		}
	}
	if (equal != 256 || ambiguous != 32 || reverse != 32)
		return -EINVAL;

	/* Используем снимок после check321. Меняем только модельный флаг ATF. */
	fault318 = reads318 = writes318 = 0;
	for (state = 0; state < 2; state++) {
		locked321 = state;
		for (region = 0; region < 2; region++) {
			for (word = 0; word < 4; word++) {
				u32 offset = (region ? 0x148 : 0x16c) + word * 0x100;
				unsigned long value = call318(READ318, offset, 0, 0, 0);

				if (value != device318.field[region][word])
					return -EINVAL;
				view[state].field[region][word] = value;
			}
		}
	}
	if (reads318 != 16 || writes318 || view[0].field[1][2] != 0xb6da28 ||
	    memcmp(&view[0], &view[1], sizeof(view[0])))
		return -EINVAL;
	pr_info("MIEL19 V322 equal=256 ambiguous=32 reverse=32 lock_views=2 writes=0\n");
	return 0;
}
