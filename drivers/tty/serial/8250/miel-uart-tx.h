/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _MIEL_UART_TX_H
#define _MIEL_UART_TX_H

#include <linux/delay.h>
#include <linux/serial_core.h>
#include <linux/serial_reg.h>

/* Часы timekeeping могут стоять. Один бюджет на кадр, включая опустошение FIFO. */
static inline int miel_uart_frame(struct uart_port *port, const u8 *buf, size_t len)
{
	unsigned int i = 0, budget = 1000;
	u32 status;

	if (len != 16 || serial_port_in(port, UART_LCR) != UART_LCR_WLEN8)
		return -EINVAL;
	for (;;) {
		status = serial_port_in(port, UART_LSR);
		if (status == U32_MAX || (status & 0xff) == 0xff)
			return -EIO;
		if (i == len && (status & UART_LSR_TEMT))
			return 0;
		if (i < len && (status & UART_LSR_THRE)) {
			serial_port_out(port, UART_TX, buf[i++]);
			continue;
		}
		if (!budget--)
			return -ETIMEDOUT;
		udelay(1);
	}
}

#endif
