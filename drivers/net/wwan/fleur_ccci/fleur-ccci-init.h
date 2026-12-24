/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef FLEUR_CCCI_INIT_H
#define FLEUR_CCCI_INIT_H

#include <linux/init.h>

int __init fleur_ccci_init(void);
int __init fleur_ccci_util_init(void);
int __init fleur_ccci_auxadc_init(void);
int ccci_get_adc_num(void);
int ccci_get_adc_val(void);
int __init fleur_modem_cd_init(void);

#endif
