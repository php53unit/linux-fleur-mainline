/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef FLEUR_MD_SUPPORT_H
#define FLEUR_MD_SUPPORT_H

/* Значение 1 может обозначать включённый MD1. Для UBIN нужен тип образа LK. */
static inline int fleur_ubin_support(int support, int lk_type,
                                     int first_ubin, int last_ubin)
{
	if (support == 1 && lk_type >= first_ubin && lk_type <= last_ubin)
		return lk_type;
	return support;
}

#endif
