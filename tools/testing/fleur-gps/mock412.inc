/* SPDX-License-Identifier: GPL-2.0-only */
static ushort mock_adie420 = 0x6635;
static unsigned int l5_requests420;
module_param(mock_adie420, ushort, 0400);
module_param(l5_requests420, uint, 0400);

static unsigned int gps_fault;
static unsigned int gps_mask, pin_mask;
module_param(gps_fault, uint, 0400);
module_param(gps_mask, uint, 0400);
module_param(pin_mask, uint, 0400);

static int mock_pin412(u8 type, bool on)
{
	if (gps_fault == 3)
		return -ENODEV;
	if (on)
		pin_mask |= BIT(type);
	else if (gps_mask & BIT(type))
		return -EBUSY;
	else
		pin_mask &= ~BIT(type);
	return 0;
}

static int mock_gps412(unsigned int seq, const u8 *payload)
{
	u8 evt[] = { 2, 6, 1, 0, 0 };
	u8 bit = BIT(payload[4]);

	if (payload[4] == 6)
		l5_requests420++;
	if (!(pin_mask & bit) || !!(gps_mask & bit) == !!payload[5])
		return -EPROTO;
	if (payload[4] == 6 && payload[5]) {
		if (gps_fault == 4)
			evt[4] = 3;
		if (gps_fault == 5)
			evt[1] = 7;
		if (gps_fault == 6)
			return mock_reply(4, seq, evt, 4, false);
		if (gps_fault == 7)
			evt[2] = 2;
		if (gps_fault >= 4)
			return mock_reply(4, seq, evt, sizeof(evt), false);
	}
	if (gps_fault == 1)
		evt[4] = 1;
	else if (gps_fault == 2) {
		/* Только транспортный ACK, ответа контроллера нет. */
		u8 h[] = { 0x80 | seq, 0, 0, 0x80 | seq };
		unsigned int i;

		for (i = 0; i < sizeof(h); i++)
			incoming[wr++ % sizeof(incoming)] = h[i];
		return 0;
	} else if (payload[5])
		gps_mask |= bit;
	else
		gps_mask &= ~bit;
	return mock_reply(4, seq, evt, sizeof(evt), false);
}
