/* SPDX-License-Identifier: GPL-2.0-only */
extern struct platform_driver miel_rear_bus;
int miel_semco_setup(struct i2c_adapter *adap, int (*valid)(void));
