/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef FLEUR_CCCI_FEATURE_H
#define FLEUR_CCCI_FEATURE_H

/* Обратная совместимость версии допустима только для реализованной функции. */
static inline int fleur_ccci_feature_matches(int ap_supported,
	unsigned int ap_version, unsigned int md_version, int backward)
{
	return ap_supported &&
		(backward ? md_version >= ap_version : md_version == ap_version);
}

#endif
