/* SPDX-License-Identifier: GPL-2.0-only */
/* Включается только в отдельную копию драйвера временного I²C8. */
#include "batch.h"
#include "rear-bus.h"

static int send_batch(void *ctx, const u8 *data, unsigned int count)
{
	struct mtk_i2c *i2c = ctx;
	/* Не ставим DMA_SAFE. Драйвер скопирует пакет со стека в DMA-буфер. */
	struct i2c_msg wr = { .addr = 0x10, .len = 4 * count, .buf = (u8 *)data };

	if (!count || count > GROUP_MAX || i2c->speed_hz != 1000000)
		return -EINVAL;
	i2c->auto_restart = 0;
	i2c->ignore_restart_irq = false;
	i2c->op = I2C_MASTER_WR;
	return mtk_i2c_do_transfer(i2c, &wr, count, 0, true);
}

static bool timings_ok(struct mtk_i2c *i2c)
{
	return mtk_i2c_readw(i2c, OFFSET_TIMING) == i2c->ac_timing.htiming &&
	       mtk_i2c_readw(i2c, OFFSET_LTIMING) == i2c->ac_timing.ltiming &&
	       mtk_i2c_readw(i2c, OFFSET_CLOCK_DIV) == i2c->ac_timing.inter_clk_div;
}

int miel_semco_setup(struct i2c_adapter *adap, int (*valid)(void))
{
	struct mtk_i2c *i2c;
	struct mtk_i2c_ac_timing slow;
	u16 timing, lt, hs;
	int rc;

	BUILD_BUG_ON(ARRAY_SIZE(init_regs) != EXPOSURE_START + 2);
	if (adap->algo != &mtk_i2c_algorithm || adap->bus_regulator)
		return -ENODEV;
	i2c = i2c_get_adapdata(adap);
	if (!i2c || i2c->dev_comp != &mt8183_compat || i2c->have_pmic ||
	    i2c->speed_hz != 100000 || i2c->clk_src_div != 1 ||
	    clk_get_rate(i2c->clocks[I2C_MT65XX_CLK_MAIN].clk) != 124800000)
		return -ENODEV;

	i2c_lock_bus(adap, I2C_LOCK_ROOT_ADAPTER);
	rc = clk_bulk_enable(I2C_MT65XX_CLK_MAX, i2c->clocks);
	if (rc)
		goto unlock;
	slow = i2c->ac_timing;
	timing = i2c->timing_reg;
	lt = i2c->ltiming_reg;
	hs = i2c->high_speed_reg;
	memset(&i2c->ac_timing, 0, sizeof(i2c->ac_timing));
	i2c->speed_hz = 1000000;
	rc = mtk_i2c_set_speed(i2c, 124800000);
	if (!rc) {
		mtk_i2c_init_hw(i2c);
		rc = timings_ok(i2c) ? upload_words(i2c, send_batch, valid) : -EIO;
	}
	/* Включая отказы посреди пачки. До возврата таймингов на шину
	 * не должны попасть EEPROM, DW9800V или команды экспозиции. */
	i2c->speed_hz = 100000;
	i2c->ac_timing = slow;
	i2c->timing_reg = timing;
	i2c->ltiming_reg = lt;
	i2c->high_speed_reg = hs;
	mtk_i2c_init_hw(i2c);
	if (!timings_ok(i2c))
		rc = -EIO;
	clk_bulk_disable(I2C_MT65XX_CLK_MAX, i2c->clocks);
unlock:
	i2c_unlock_bus(adap, I2C_LOCK_ROOT_ADAPTER);
	return rc;
}
