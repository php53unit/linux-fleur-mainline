/* SPDX-License-Identifier: GPL-2.0-only */
static const struct window32 {
	const char *name;
	u32 start, size;
} windows32[CS_AREAS] = {
	[CS_MCU] = { "mcu", 0x18002000, 0x1000 },
	[CS_OFF] = { "misc-off", 0x180b1000, 0x1000 },
	[CS_ON] = { "misc-on", 0x180c1000, 0x1000 },
	[CS_AFE] = { "afe", 0x180b3000, 0x108 },
	[CS_RF] = { "rf-spi", 0x180c6000, 0x100 },
};

static bool window32_ok(unsigned int i, u64 addr, u64 size)
{
	return i < CS_AREAS && addr == windows32[i].start && size == windows32[i].size;
}

/* Контроллер принимает только две пары адрес/пуск для первичного A-die.
 * Неподтверждённый старт нельзя повторять или отменять встречной записью. */
static bool cmd32(bool armed, unsigned int count, u32 offset, u32 value)
{
	return count < 2 && (armed ? offset == 0x54 && !value :
				offset == 0x50 && value == 0xb024);
}

static bool reg32_ok(enum cs_area area, u32 off, bool write)
{
	unsigned int i;

	if ((unsigned int)area >= CS_AREAS || off & 3 || off > windows32[area].size - 4)
		return false;
	if (area == CS_RF)
		return write ? off == 0x50 || off == 0x54 : !off || off == 0x58;
	if (area == CS_MCU)
		return !write && (!off || off == 4);
	if (area == CS_OFF)
		return !write && (off == 0x10 || off == 0x1c);
	for (i = 0; i < ARRAY_SIZE(cs_patches); i++)
		if (cs_patches[i].area == area && cs_patches[i].offset == off)
			return true;
	return false;
}
