/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef MIEL_RAILS401_API_H
#define MIEL_RAILS401_API_H
/* Управляемое включение линий PRIMARY_ADIE VCN33 и VCN28 из miel-pwrap.
 * У каждой линии свои on_by_us/blocked; повтор после ошибки запрещён. */
struct rails401_profile {
	u16 v33[6];
	u16 v28[4];
};

int miel_pwrap_vcn33_switch(bool on);
int miel_pwrap_vcn28_switch(bool on);
int miel_pwrap_rails401_profile(struct rails401_profile *out);
#endif
