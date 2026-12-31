/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef MIEL_PULSE393_API_H
#define MIEL_PULSE393_API_H
/* Управляемый переход VCN18 из miel-pwrap; повтор после ошибки запрещён. */
int miel_pwrap_vcn393_switch(bool on);
#endif
