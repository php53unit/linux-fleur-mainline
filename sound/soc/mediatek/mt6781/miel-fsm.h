// SPDX-License-Identifier: GPL-2.0-only
#ifndef MIEL_FSM_H
#define MIEL_FSM_H

/* Формат заводского набора K7S. Все смещения в файле little-endian. */
struct miel_fsm_view {
	const unsigned char *common, *scene;
	unsigned int common_count, scene_count, tcoef;
};

static inline unsigned int miel_le16(const unsigned char *p)
{
	return p[0] | (p[1] << 8);
}

static inline unsigned int miel_fsm_crc(const unsigned char *p, unsigned long n)
{
	unsigned int crc = 0;
	int i;

	while (n--) {
		crc ^= *p++;
		for (i = 0; i < 8; i++)
			crc = (crc >> 1) ^ ((crc & 1) ? 0xa001 : 0);
	}
	return crc;
}

static inline int miel_fsm_unit_ok(const unsigned char *p)
{
	unsigned int bits = miel_le16(p);
	unsigned int pos = (bits >> 8) & 15, len = bits >> 12;

	/* Специальные команды задержки и ожидания в этом наборе не нужны. */
	return pos + len < 16 && !(pos == 15 && len);
}

static inline int miel_fsm_parse(const unsigned char *b, unsigned long size,
				 unsigned int addr, struct miel_fsm_view *out)
{
	unsigned long o, end, idx, p;
	unsigned int i, j, n, type, count, stride;
	struct miel_fsm_view v = { 0 };

	/* Разрешён только проверенный набор K7S с двумя FS1815. */
	if (!b || !out || size != 1138 || miel_le16(b) != 0x100 ||
	    miel_le16(b + 22) != size || miel_le16(b + 24) != 0xa0a7 ||
	    miel_fsm_crc(b + 26, size - 26) != 0xa0a7 ||
	    miel_le16(b + 26) != 2 || (addr != 0x34 && addr != 0x35))
		return -1;
	for (i = 0; i < 2; i++) {
		if (miel_le16(b + 30 + 4 * i) != 0)
			return -1;
		o = miel_le16(b + 28 + 4 * i);
		if (o > size || size - o < 40)
			return -1;
		n = miel_le16(b + o + 22);
		if (n > (size - o) / 2 || n < 20)
			return -1;
		end = o + 2 * n;
		if (miel_fsm_crc(b + o + 26, end - o - 26) != miel_le16(b + o + 24))
			return -1;
		if (miel_le16(b + o + 30) != addr)
			continue;
		if (b[o + 2] != 'K' || b[o + 3] != '7' || b[o + 4] != 'S' ||
		    miel_le16(b + o + 32) != 0x1210)
			return -1;
		idx = o + 40;
		n = miel_le16(b + o + 26);
		if (n != 3 || end < idx || (end - idx) / 4 < n)
			return -1;
		for (j = 0; j < n; j++) {
			type = miel_le16(b + idx + 4 * j + 2);
			p = idx + miel_le16(b + idx + 4 * j);
			if (p < idx + 4 * n || p > end || end - p < 2)
				return -1;
			count = miel_le16(b + p);
			stride = type == 3 ? 6 : 4;
			if (type < 1 || type > 3 || (end - p - 2) / stride < count)
				return -1;
			if (type == 1) {
				if (count < 2)
					return -1;
				v.tcoef = miel_le16(b + p + 4);
				if (v.tcoef > 0x7fff)
					return -1;
			} else {
				for (unsigned int k = 0; k < count; k++) {
					unsigned long q = p + 2 + k * stride + (type == 3 ? 2 : 0);

					if (!miel_fsm_unit_ok(b + q))
						return -1;
				}
				if (type == 2) {
					v.common = b + p + 2;
					v.common_count = count;
				} else {
					v.scene = b + p + 2;
					v.scene_count = count;
				}
			}
		}
		if (!v.common || !v.scene || !v.tcoef)
			return -1;
		*out = v;
		return 0;
	}
	return -1;
}
#endif
