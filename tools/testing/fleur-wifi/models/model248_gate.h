/* SPDX-License-Identifier: GPL-2.0-only */
static const u32 steps248[] = { 0x40000, 0x4000, 0x2000, 0x10000 };
static bool match248(u32 ack, bool power)
{
	u32 prot = BIT(16) | BIT(13) | BIT(14);
	return !((ack & prot) != (power ? 0 : prot) ||
	    (ack & BIT(18)) != (power ? 0 : BIT(18)));
}
