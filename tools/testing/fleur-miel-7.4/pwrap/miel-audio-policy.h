/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef MIEL_AUDIO_POLICY_H
#define MIEL_AUDIO_POLICY_H

#ifdef __KERNEL__
#include <linux/errno.h>
#else
#include <errno.h>
#endif

/* Общие регистры изменяем только в пределах аудиобитов. */
static inline unsigned int miel_audio_shared_mask(unsigned int reg)
{
	switch (reg) {
	case 0x07ac: return 1U << 13;
	case 0x00d8: return 0x0fff;
	case 0x00de: return 0x0fff;
	case 0x0088: return 0xff00;
	default: return 0;
	}
}

static inline unsigned int miel_audio_protect_mask(unsigned int reg)
{
	switch (reg) {
	case 0x2408: return 0x3000;
	case 0x2414:
	case 0x2416: return 0x0010;
	default: return 0;
	}
}

static inline int miel_audio_readable(unsigned int reg)
{
	return !(reg & 1) &&
		((reg >= 0x2200 && reg <= 0x249e) || miel_audio_shared_mask(reg));
}

/* Защитные биты нельзя менять даже при полной записи регистра. */
static inline int miel_audio_value(unsigned int reg, unsigned int old,
				   unsigned int value, unsigned int *out)
{
	unsigned int shared = miel_audio_shared_mask(reg);
	unsigned int protect = miel_audio_protect_mask(reg);

	if (!miel_audio_readable(reg) || value > 0xffff ||
	    ((old ^ value) & protect))
		return 0;
	*out = shared ? ((old & ~shared) | (value & shared)) : value;
	return 1;
}

/* VAUD28 доступен только отдельному регулятору. */
static inline unsigned int miel_audio_rail_value(unsigned int old, int enabled)
{
	return (old & ~1U) | !!enabled;
}

/* Одна последовательность чтения, изменения и проверки для PMIC и модели. */
struct miel_audio_rail_io {
	int (*read)(void *context, unsigned int *value);
	int (*write)(void *context, unsigned int value);
};

static inline int miel_audio_rail_update(const struct miel_audio_rail_io *io,
					 void *context, int enabled)
{
	unsigned int before, after, value;
	int ret;

	ret = io->read(context, &before);
	if (ret)
		return ret;
	value = miel_audio_rail_value(before, enabled);
	if (value != before) {
		ret = io->write(context, value);
		if (ret)
			return ret;
	}
	ret = io->read(context, &after);
	if (ret)
		return ret;
	return !!(after & 1) == !!enabled ? 0 : -EIO;
}

#endif
