// SPDX-License-Identifier: GPL-2.0-only
#ifndef MIEL_AXI_DRAIN406_H
#define MIEL_AXI_DRAIN406_H

struct axi_drain406 {
	u32 request, ack;
	bool valid, fresh_barrier, responses_drained;
};

/* ACK подтверждает защиту шины. Наличие отдельных доказательств
 * завершения транзакций и свежести относится к этому сеансу. */
static int axi_drain406_check(const struct axi_drain406 *s)
{
	if (!s->valid || s->request == U32_MAX || s->ack == U32_MAX)
		return -ENODATA;
	if ((s->request & 0x56000) != 0x56000 ||
	    (s->ack & 0x56000) != 0x56000)
		return -EAGAIN;
	if (!s->fresh_barrier || !s->responses_drained)
		return -ENODATA;
	return 0;
}
#endif
