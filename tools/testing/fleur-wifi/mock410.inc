// SPDX-License-Identifier: GPL-2.0-only
/* Независимые байтовые векторы: сверяем и исходящие пакеты, и все ACK.
 * Код включается только для virt. */
static unsigned int fault410;
module_param(fault410, uint, 0000);
static const u8 tx410[][16] = {
	{0x80,0x40,5,0,1,4,1,0,4,0,0},
	{0x80,0x40,9,0,1,4,5,0,3,0xdb,0x0e,0x68,1,0,0},
	{0x87,0x40,5,0xcc,1,4,1,0,4,0x6c,0xf3},
	{0x88,0x40,9,0xd1,1,2,5,0,0x11,0x81,0x67,0,0,0xbc,0xa9},
	{0x91,0x40,0x5,0xd6,0x1,0x2,0x1,0x0,0x12,0xed,0xb5},
	{0x9a,0x40,0x6,0xe0,0x1,0x10,0x2,0x0,0x15,0x1,0xe,0xfa},
	{0xa3,0x40,0x8,0xeb,0x1,0x2,0x4,0x0,0x10,0x3,0x80,0xe,0xf7,0x4c},
	{0xac,0x40,0x8,0xf4,0x1,0x14,0x4,0x0,0x7,0x2,0x0,0x2,0xb5,0x3c},
	{0xb5,0x40,0x5,0xfa,0x1,0x14,0x1,0x0,0x1,0xa8,0x30},
};
static const u8 rx410[][20] = {
	{0x80,0x40,10,0,2,4,6,0,0,4,0x11,0,0,0,0,0},
	{0x80,0x40,6,0,2,4,2,0,0,3,0,0},
	{0x80,0,0,0x80,0x80,0x40,10,0xca,2,4,6,0,0,4,0xdb,0x0e,0x68,1,0x57,0xc7},
	{0x89,0x40,5,0xce,2,2,1,0,0,0x29,0xb8},
	{0x92,0x40,0x9,0xdb,0x2,0x2,0x5,0x0,0x0,0x0,0x0,0x0,0x0,0xcd,0xb9},
	{0x9b,0x40,0x5,0xe0,0x2,0x10,0x1,0x0,0x0,0x2c,0xc0},
	{0xa4,0x40,0x5,0xe9,0x2,0x2,0x1,0x0,0x0,0x29,0xb8},
	{0xad,0x40,0x6,0xf3,0x2,0x14,0x2,0x0,0x0,0x7,0x71,0x9b},
	{0xb6,0x40,0x6,0xfc,0x2,0x14,0x2,0x0,0x0,0x1,0xf1,0x99},
};
static unsigned int cmd410, pos410;
static u8 data410[564];
static unsigned int limit410;
static bool need_ack410;

static int btif_open410(struct conn_hw *hw)
{
	if (!hw || !of_machine_is_compatible("linux,dummy-virt") ||
	    of_machine_is_compatible("mediatek,mt6781"))
		return -ENODEV;
	return fault410 == 1 ? -EBUSY : 0;
}

static int btif_tx410(const u8 *p, u32 n)
{
	if (need_ack410) {
		u8 h = 0x80 | (cmd410 - 3);

		if (n != 4 || p[0] != h || p[1] || p[2] || p[3] != h)
			return -EINVAL;
		need_ack410 = false;
		return 0;
	}
	if (cmd410 >= ARRAY_SIZE(tx410) || n != tx410[cmd410][2] + 6 ||
	    memcmp(p, tx410[cmd410], n))
		return -EINVAL;
	limit410 = sizeof(rx410[0]);
	memcpy(data410, rx410[cmd410], limit410);
	if (fault410 >= 10 && fault410 <= 12 && cmd410 == 8) {
		memset(data410, 0, sizeof(data410));
		memcpy(data410, "\x80\x50\x6c\x3c", 4);
		memcpy(data410 + 4, "diagnostic frame", 16);
		limit410 = fault410 == 12 ? 20 : 114;
		if (fault410 == 10) {
			memcpy(data410 + 114, rx410[cmd410], 12);
			limit410 = 126;
		}
	}
	if (fault410 == 3 && cmd410 == 1)
		data410[2] = 0xff;
	if (fault410 == 4 && cmd410 == 2)
		data410[19] ^= 1;
	if (fault410 == 5 && cmd410 == 3) {
		data410[0] = 0x80;
		data410[3] = 0xc5;
	}
	if (fault410 == 6 && cmd410 == 8) {
		data410[8] = 1;
		data410[10] = 0xf0;
		data410[11] = 9;
	}
	if (fault410 == 8 && cmd410 == 8) {
		data410[9] = 0;
		data410[10] = 0x30;
		data410[11] = 0x59;
	}
	if (fault410 == 9 && cmd410 == 8) {
		data410[9] = 2;
		data410[10] = 0xb1;
		data410[11] = 0x98;
	}
	if (fault410 >= 13 && fault410 <= 17 && cmd410 == 8) {
		static const struct { u8 opcode, status, sub; u16 crc; } cases[] = {
			{20, 0, 1, 0x8019},
			{20, 0, 1, 0x8018},
			{19, 0, 1, 0x7dd3},
			{20, 1, 1, 0x0c34},
			{20, 0, 3, 0x59c7},
		};
		unsigned int i = fault410 - 13;

		memset(data410, 0, sizeof(data410));
		memcpy(data410, "\xb6\x42\x2e\x26\x02\x14\x2a\x02", 8);
		data410[5] = cases[i].opcode;
		data410[8] = cases[i].status;
		data410[9] = cases[i].sub;
		data410[562] = cases[i].crc;
		data410[563] = cases[i].crc >> 8;
		limit410 = sizeof(data410);
	}
	need_ack410 = cmd410 >= 2;
	pos410 = 0;
	cmd410++;
	return 0;
}

static int btif_rx410(u8 *p, u32 n, unsigned long end)
{
	if ((fault410 == 2 && cmd410 == 1) ||
	    (fault410 == 7 && cmd410 == 3 && pos410 == 4))
		return -ETIMEDOUT;
	if (n > limit410 - pos410)
		return -ETIMEDOUT;
	memcpy(p, data410 + pos410, n);
	pos410 += n;
	return 0;
}
