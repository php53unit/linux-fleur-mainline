/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef FLEUR_MD1_CLK_H
#define FLEUR_MD1_CLK_H

struct device;
struct clk;
struct clk *fleur_md1_get_gate(struct device *dev, const char *name);

#endif
