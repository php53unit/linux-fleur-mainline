// SPDX-License-Identifier: GPL-2.0-only
/* Однокадровый путь SENINF -> MUX0 -> CAMSV. Сериализацию обеспечивает очередь. */
#include <linux/delay.h>
#include <linux/iopoll.h>
#include "rx.h"

const struct mode modes[N_INPUTS] = {
	[FRONT] = { "IMX471", 2304, 1696, V4L2_PIX_FMT_SBGGR10P, 4, false },
	[REAR] = { "S5KHM2SD Semco", 3968, 2944, V4L2_PIX_FMT_SGBRG10P, 3, true },

};

int rx_check(struct receiver *r, dma_addr_t addr, size_t len)
{
	const struct route *p;
	size_t n;

	if (r->input != INPUT || !addr || !IS_ALIGNED(addr, 16))
		return -EINVAL;
	p = &r->route[r->input];
	if (p->tg > 12 || p->seninf >= 6 || p->pixels > 2)
		return -EINVAL;
	n = image_bytes(&modes[r->input]);
	if (len < n)
		return -ENOSPC;
	/* IMGO принимает 32 бита. Проверяем конец диапазона до записи адреса. */
	if (addr > U32_MAX - (n - 1) || !r->ops->mapped(r, addr, n))
		return -ERANGE;
	return 0;
}

static int reset_sv(struct receiver *r)
{
	const struct rx_ops *io = r->ops;
	u32 val;
	int ret;

	io->write(r, SV, SV_RESET, 0);
	io->write(r, SV, SV_RESET, 1);
	ret = read_poll_timeout(io->read, val, (val & 3) == 3, 20, 10000,
				false, r, SV, SV_RESET);
	if (ret)
		return ret;
	io->write(r, SV, SV_RESET, 4);
	io->write(r, SV, SV_RESET, 0);
	return 0;
}

static void route_on(struct receiver *r)
{
	const struct rx_ops *io = r->ops;
	const struct route *p = &r->route[r->input];
	u32 shift = 8 * (p->tg % 4);

	r->old_top = io->read(r, SEN, TOP_MUX);
	r->old_tg = io->read(r, SEN, CAM_MUX(p->tg));
	r->old_gate = io->read(r, SEN, CAM_GATE);
	r->old_mux = io->read(r, SEN, MUX_CTRL);
	r->old_mux_ext = io->read(r, SEN, MUX_EXT);
	io->write(r, SEN, TOP_MUX, (r->old_top & ~0xf) | p->seninf);
	io->write(r, SEN, CAM_MUX(p->tg), r->old_tg & ~(0xf << shift));
	io->write(r, SEN, MUX_EXT, (r->old_mux_ext & ~0x30f) | 8 | (p->pixels << 8));
	io->write(r, SEN, MUX_CTRL, r->old_mux | 6);
	io->write(r, SEN, MUX_CTRL, r->old_mux & ~6);
	io->write(r, SEN, MUX_CTRL, (r->old_mux & ~6) | 1);
	io->write(r, SEN, CAM_GATE, r->old_gate | BIT(p->tg));
	r->armed = true;
}

int rx_stop(struct receiver *r)
{
	const struct rx_ops *io = r->ops;
	int ret = 0, err;
	u8 tg;

	if (!r->powered)
		return 0;
	tg = r->route[r->input].tg;
	if (r->armed) {
		io->write(r, SV, SV_VIEW, 0);
		if (r->feeding) {
			if (io->source(r, false))
				pr_warn("stream off via hardware reset\n");
			r->feeding = false;
		}
		io->write(r, SV, SV_SENSOR, 0);
		io->write(r, SV, SV_INT_EN, 0);
		err = reset_sv(r);
		if (err)
			r->fault = true;
		ret = ret ?: err;
		io->write(r, SEN, CAM_GATE, r->old_gate);
		io->write(r, SEN, MUX_CTRL, r->old_mux);
		io->write(r, SEN, MUX_EXT, r->old_mux_ext);
		io->write(r, SEN, CAM_MUX(tg), r->old_tg);
		io->write(r, SEN, TOP_MUX, r->old_top);
		r->armed = false;
	}
	err = io->power(r, false);
	r->powered = false;
	r->fault |= !!(ret || err);
	return ret ?: err;
}

int rx_start(struct receiver *r, dma_addr_t addr, size_t len)
{
	const struct rx_ops *io = r->ops;
	const struct mode *m;
	int ret;

	if (r->fault)
		return -EIO;
	if (r->powered)
		return -EBUSY;
	ret = rx_check(r, addr, len);
	if (ret)
		return ret;
	/* Проверяем согласованный выход CSI до включения приёмника и DMA. */
	ret = io->check_input(r);
	if (ret)
		return ret;
	m = &modes[r->input];
	ret = io->power(r, true);
	if (ret)
		return ret;
	r->powered = true;
	/* Для первого кадра используем только свободный мультиплексор. */
	if ((io->read(r, SEN, MUX_CTRL) & 1) ||
	    (io->read(r, SEN, CAM_GATE) & BIT(r->route[r->input].tg)) ||
	    (io->read(r, SV, SV_VIEW) & 1) ||
	    (io->read(r, SEN, TM_CTL) & 1)) {
		ret = -EBUSY;
		goto off;
	}
	ret = reset_sv(r);
	if (ret)
		goto off;
	route_on(r);
	io->write(r, SV, SV_CLK, BIT(15) | BIT(2) | BIT(0));
	io->write(r, SV, SV_FMT, r->route[r->input].fmt_sel);
	io->write(r, SV, SV_WIDTH, m->width << 16);
	io->write(r, SV, SV_HEIGHT, m->height << 16);
	io->write(r, SV, SV_ADDR, lower_32_bits(addr));
	io->write(r, SV, SV_XSIZE, row_bytes(m) - 1);
	io->write(r, SV, SV_YSIZE, m->height - 1);
	io->write(r, SV, SV_STRIDE, stride(m));
	io->write(r, SV, SV_HEADER_CTL, 0);
	io->read(r, SV, SV_STATUS);
	io->write(r, SV, SV_INT_EN, SV_ERRORS | SV_SOF | SV_DONE | BIT(12) | BIT(0));
	ret = before_enable(r);
	if (ret)
		goto off;
	/* Загрузить теневые регистры до запуска TG. */
	io->write(r, SV, SV_EN, BIT(30) | BIT(28) | BIT(4) | BIT(2) | BIT(0));
	io->write(r, SV, SV_EN, BIT(28) | BIT(4) | BIT(2) | BIT(0));
	io->write(r, SV, SV_EN, BIT(30) | BIT(28) | BIT(4) | BIT(2) | BIT(0));
	io->write(r, SV, SV_SENSOR, BIT(13) | BIT(0));
	r->feeding = true;
	ret = io->source(r, true);
	if (ret)
		goto off;
	/* Два переходных кадра Sony и три Samsung пропускаем без записи IMGO.
	 * Выдержка и усиление применяются с задержкой в самом сенсоре. */
	msleep(INPUT == FRONT ? 83 : 116);
	if (io->read(r, SV, SV_STATUS) & SV_ERRORS) {
		ret = -EIO;
		goto off;
	}
	io->write(r, SV, SV_VIEW, BIT(1) | BIT(0));
	return 0;
off:
	rx_stop(r);
	return ret;
}

int rx_wait(struct receiver *r, unsigned int timeout_us)
{
	ktime_t deadline;
	u32 status = 0;

	if (!r->feeding || !timeout_us || timeout_us > 1000000)
		return -EINVAL;
	deadline = ktime_add_us(ktime_get(), timeout_us);
	do {
		status |= r->ops->read(r, SV, SV_STATUS);
		if (status & SV_ERRORS)
			return -EIO;
		if (status & SV_DONE)
			return (status & SV_SOF) ? 0 : -EPROTO;
		usleep_range(300, 600);
	} while (ktime_before(ktime_get(), deadline));
	return -ETIMEDOUT;
}
