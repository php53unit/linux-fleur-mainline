/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef FLEUR_MD1_PMIC_H
#define FLEUR_MD1_PMIC_H

struct device;
int fleur_md1_pmic_acquire(struct device *dev);
int fleur_md1_pmic_prepare(void);
int fleur_md1_pmic_release(void);
#endif
