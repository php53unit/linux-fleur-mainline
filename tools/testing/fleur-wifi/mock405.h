// SPDX-License-Identifier: GPL-2.0-only
/* Только QEMU. Последовательность выполняет тот же код run_conn405. */
static unsigned int scenario;
module_param(scenario, uint, 0000);

static u32 m_reg[CONN405_AREAS][0x1000 / 4];
static u32 m_key, m_sta, m_sta2, m_ctl, m_req0, m_req1, m_ccif;
static u32 m_ccu;
static u8 m_v18, m_v33, m_v28;
static u8 m_key_stale;
static bool m_key_probe_read_fail;
static bool m_key_mask;
static int m_rst;
static bool m_active_cleared;
static bool m_failed_once;
static bool m_pin_applied;
static bool m_ccu_applied;
static u32 m_rf_cmd;
static bool m_rf_pending;
static int m_rf_reads;
static bool m_ident_applied;

static void mock_store(enum conn405_area area, u16 off, u32 value)
{
	if ((unsigned int)area < CONN405_AREAS && !(off & 3) && off < 0x1000)
		m_reg[area][off / 4] = value;
}

static int mock_prepare(void *ctx, struct conn_result *r)
{
	(void)ctx;
	if (!of_machine_is_compatible("linux,dummy-virt") || scenario == 1) {
		conn_block(r, "board");
		return -ENODEV;
	}
	if (scenario == 2) {
		conn_block(r, "slot");
		return -EPERM;
	}
	if (scenario == 3) {
		conn_block(r, "mode");
		return -EPERM;
	}
	memset(m_reg, 0, sizeof(m_reg));
	m_key = 0x0b150001;
	m_sta = m_sta2 = 0;
	m_ctl = 0x12;
	m_req0 = m_req1 = 0;
	m_ccif = 0;
	m_ccu = 0x10000001;
	m_v18 = 0;
	m_v33 = m_v28 = 0;
	m_rst = 1;
	m_active_cleared = false;
	m_failed_once = false;
	m_pin_applied = false;
	m_ccu_applied = false;
	m_rf_cmd = 0;
	m_rf_pending = false;
	m_rf_reads = 0;
	m_ident_applied = false;
	m_key_stale = 0;
	m_key_probe_read_fail = false;
	m_key_mask = false;
	m_reg[CONN405_MCU][0x00 / 4] = 0x00008a00;
	m_reg[CONN405_MCU][0x04 / 4] = 0x00008a00;
	m_reg[CONN405_MISC_OFF][0x10 / 4] = 0x100b0000;
	m_reg[CONN405_MISC_OFF][0x1c / 4] = 0x00000002;
	m_reg[CONN405_MISC_ON][0x240 / 4] = 0x00000080;
	m_reg[CONN405_AFE][0x30 / 4] = 0x11111111;
	m_reg[CONN405_AFE][0x104 / 4] = 0x22222222;

	switch (scenario) {
	case 4:
		m_key = 0;
		break;
	case 5:
		m_sta = m_sta2 = 2;
		break;
	case 6:
		m_ctl = 0x0d;
		break;
	case 7:
		m_req0 = 0x16000;
		m_req1 = 0x40000;
		break;
	case 8:
		m_rst = 0;
		break;
	case 9:
		m_v18 = 7;
		break;
	case 10:
		m_ccif = 1;
		break;
	case 31:
		m_reg[CONN405_MISC_OFF][0x10 / 4] = 0;
		break;
	case 32:
		m_reg[CONN405_MISC_OFF][0x1c / 4] = 0x1;
		break;
	case 54:
		m_reg[CONN405_MISC_ON][0x500 / 4] = 1;
		break;
	case 65:
		m_v28 = 7;
		break;
	case 66:
		m_v33 = 7;
		break;
	case 82:
		m_key = 0x00000001;
		m_key_mask = true;
		break;
	}
	return 0;
}

static void mock_finish(void *ctx)
{
	(void)ctx;
}

static u32 mock_rd_mcu(void)
{
	if (m_rst)
		return scenario == 24 ? 0xffffffff : 0;
	if (scenario == 26)
		return 0;
	if (scenario == 27)
		return 0xdeadfeed;
	return 0x1d1e;
}

static int mock_rd_reg(void *ctx, enum conn405_area area, u16 off, u32 *value)
{
	bool active = (m_ctl & 0x1f) == 0x0d;
	u32 ack0, ack1;

	(void)ctx;
	if (!value)
		return -EINVAL;
	if (area == CONN405_SPM) {
		switch (off) {
		case 0x000:
			if (scenario == 81 && m_key_probe_read_fail) {
				m_key_probe_read_fail = false;
				return -EIO;
			}
			if (m_key_stale) {
				m_key_stale--;
				*value = 0x0b150001;
				return 0;
			}
			*value = m_key_mask ? (m_key & 0xffff) : m_key;
			return 0;
		case 0x16c:
			*value = m_sta;
			return 0;
		case 0x170:
			*value = m_sta2;
			return 0;
		case 0x304:
			*value = m_ctl;
			return 0;
		default:
			*value = 0;
			return 0;
		}
	}
	if (area == CONN405_INFRA) {
		if (off == 0xc14) {
			*value = m_ccu;
			return 0;
		}
		if (active) {
			ack0 = (m_req0 & 0x16000) ? 0x16000 : 0;
			ack1 = (m_req1 & 0x40000) ? 0x40000 : 0;
			if (scenario == 20 && !m_req0 && !m_req1) {
				ack0 = 0;
				ack1 = 0x40000;
			}
		} else {
			ack0 = 0x10000 | (m_req0 ? 0x06000 : 0);
			ack1 = 0x40000;
		}
		switch (off) {
		case 0x220:
			*value = m_req0;
			return 0;
		case 0x228:
			*value = ack0;
			return 0;
		case 0x250:
			*value = m_req1;
			return 0;
		case 0x258:
			*value = ack1;
			return 0;
		case 0x0c8:
			*value = m_ccif ? BIT(24) : 0;
			return 0;
		default:
			*value = 0;
			return 0;
		}
	}
	if (area == CONN405_MCU && off == 0x600) {
		*value = mock_rd_mcu();
		return 0;
	}
	if (area == CONN405_RF) {
		if (off == CONN405_RF_STATUS) {
			if (scenario == 47) {
				*value = BIT(0);
				return 0;
			}
			if (m_rf_pending) {
				*value = BIT(5);
				m_rf_pending = false;
				return 0;
			}
			*value = 0;
			return 0;
		}
		if (off == CONN405_RF_RDAT) {
			u32 id = 0;

			if (scenario == 49)
				id = (m_rf_reads++ == 0) ? 0x6631 : 0x6635;
			else if (scenario == 50)
				id = 0x1234;
			else if (scenario == 46 && m_rf_cmd == 0xb02c)
				id = 0x6635;
			else if (scenario != 46 && m_rf_cmd == 0xb024)
				id = 0x6631;
			*value = id << 16;
			return 0;
		}
		*value = 0;
		return 0;
	}
	if ((unsigned int)area >= CONN405_AREAS || (off & 3) || off >= 0x1000)
		return -EIO;
	*value = m_reg[area][off / 4];
	return 0;
}

static int mock_wr_reg(void *ctx, enum conn405_area area, u16 off, u32 value)
{
	u32 old_ctl;

	(void)ctx;
	if (area == CONN405_RF) {
		if (off == CONN405_RF_ADDR)
			m_rf_cmd = value;
		else if (off == CONN405_RF_WDAT && scenario != 48)
			m_rf_pending = true;
		return 0;
	}
	if (area == CONN405_MISC_ON) {
		if (off == CONN405_ADIE_CTL) {
			if (scenario == 51 && !m_failed_once &&
			    (value & BIT(0)) == 0 &&
			    (m_reg[area][off / 4] & BIT(0))) {
				m_failed_once = true;
				return 0;
			}
			mock_store(area, off, value);
			return 0;
		}
		if (off == CONN405_ADIE_RSV) {
			if (scenario == 52 && !m_failed_once &&
			    (value & CONN405_ADIE_MASK) == CONN405_PRIMARY_ID) {
				mock_store(area, off,
					   m_reg[area][off / 4] & ~CONN405_ADIE_MASK);
				m_failed_once = true;
				return 0;
			}
			if (scenario == 53 && m_ident_applied &&
			    !m_failed_once &&
			    (value & CONN405_ADIE_MASK) != CONN405_PRIMARY_ID) {
				m_failed_once = true;
				return 0;
			}
			mock_store(area, off, value);
			if ((value & CONN405_ADIE_MASK) == CONN405_PRIMARY_ID) {
				m_ident_applied = true;
				if (scenario == 60 && !m_failed_once) {
					m_v33 = 0;
					m_v28 = 0;
					m_failed_once = true;
				}
			}
			return 0;
		}
	}
	if (area == CONN405_SPM) {
		if (off == 0x000) {
			u16 hi = value >> 16;

			if (scenario == 68 && hi == 0x0b16)
				return -EIO;
			if (scenario == 69 && hi == 0x0b16) {
				m_key = value ^ 0x10000;
				return 0;
			}
			if (scenario == 70 && hi == 0x0b15)
				return -EIO;
			if (scenario == 71 && hi == 0x0b15) {
				m_key = value ^ 0x10000;
				return 0;
			}
			if (scenario == 76 && value == 0x0b160001) {
				m_key = value;
				m_key_stale = 2;
				return 0;
			}
			if (scenario >= 77 && scenario <= 79 &&
			    hi == 0x0b16) {
				if (value == 0x0b160000)
					m_key = scenario == 77 ? 0x0b160000 :
						scenario == 78 ? 0 : 1;
				return 0;
			}
			if (scenario == 80 && value == 0x0b160000)
				return -EIO;
			if (scenario == 80 && hi == 0x0b16)
				return 0;
			if (scenario == 81 && value == 0x0b160000) {
				m_key = value;
				m_key_probe_read_fail = true;
				return 0;
			}
			if (scenario == 81 && hi == 0x0b16)
				return 0;
			m_key = value;
			return 0;
		}
		if (off != 0x304)
			return 0;
		old_ctl = m_ctl;
		m_ctl = value & 0x1f;
		m_sta = (m_ctl & BIT(2)) ? 2 : 0;
		m_sta2 = (m_ctl & BIT(3)) ? 2 : 0;
		if (scenario == 14) {
			m_sta = 0;
			m_sta2 = 0;
		}
		if (scenario == 15)
			m_sta2 = 0;
		if (scenario == 16 && (m_ctl & 0x1f) == 0x1e)
			m_ccif = 1;
		if (scenario == 17 && (m_ctl & 0x1f) == 0x0d)
			m_ccif = 1;
		if (scenario == 18 && old_ctl != 0x12 &&
		    (m_ctl & 0x1f) == 0x12) {
			m_sta = 0;
			m_sta2 = 2;
		}
		return 0;
	}
	if (area == CONN405_INFRA) {
		if (off == 0xc14) {
			if (scenario == 30 && value == 0 &&
			    !m_failed_once) {
				m_ccu = 1;
				m_failed_once = true;
			} else if (scenario == 44 && m_ccu_applied &&
				   !m_failed_once && value != 0) {
				m_failed_once = true;
			} else {
				m_ccu = value;
				if (value == 0)
					m_ccu_applied = true;
			}
			return 0;
		}
		switch (off) {
		case 0x2a0:
			if (!(scenario == 22 && m_active_cleared))
				m_req0 |= value & 0x16000;
			break;
		case 0x2a8:
			if (!(scenario == 22 && m_active_cleared))
				m_req1 |= value & 0x40000;
			break;
		case 0x2a4:
			if (!(scenario == 21 && (m_ctl & 0x1f) == 0x0d) &&
			    !(scenario == 23 &&
			      (m_ctl & 0x1f) != 0x0d)) {
				m_req0 &= ~(value & 0x16000);
				if ((m_ctl & 0x1f) == 0x0d) {
					m_active_cleared = true;
					if (scenario == 59 && !m_failed_once) {
						m_v33 = 0;
						m_v28 = 0;
						m_failed_once = true;
					}
				}
			}
			break;
		case 0x2ac:
			if (!(scenario == 21 && (m_ctl & 0x1f) == 0x0d) &&
			    !(scenario == 23 &&
			      (m_ctl & 0x1f) != 0x0d)) {
				m_req1 &= ~(value & 0x40000);
				if ((m_ctl & 0x1f) == 0x0d)
					m_active_cleared = true;
			}
			break;
		}
		return 0;
	}
	if ((unsigned int)area >= CONN405_AREAS || (off & 3) || off >= 0x1000)
		return -EIO;

	if (area == CONN405_GPIO && off == 0x480) {
		if (scenario == 45 && m_pin_applied && !m_failed_once &&
		    (value & CONN405_PIN24_MASK) != CONN405_PIN24_VAL) {
			m_failed_once = true;
			return 0;
		}
		if ((value & CONN405_PIN24_MASK) == CONN405_PIN24_VAL)
			m_pin_applied = true;
		mock_store(area, off, value);
		return 0;
	}
	if (area == CONN405_IOCFG && off == 0xc00) {
		if (scenario == 29 && !m_failed_once &&
		    (value & CONN405_IO_MASK) == CONN405_IO_VAL) {
			mock_store(area, off,
				   (m_reg[area][off / 4] & ~CONN405_IO_MASK) |
				   (CONN405_IO_VAL ^ 1));
			m_failed_once = true;
			return 0;
		}
		if (scenario == 45 && m_pin_applied && !m_failed_once &&
		    (value & CONN405_IO_MASK) != CONN405_IO_VAL) {
			m_failed_once = true;
			return 0;
		}
		if ((value & CONN405_IO_MASK) == CONN405_IO_VAL)
			m_pin_applied = true;
	}
	if (scenario >= 33 && scenario <= 42) {
		const struct conn_patch *p =
			&conn405_patches[scenario - 33];

		if (area == p->area && off == p->off &&
		    (value & p->mask) == p->val && !m_failed_once) {
			mock_store(area, off,
				   (m_reg[area][off / 4] & ~p->mask) |
				   (p->val ^ (p->mask & (0u - p->mask))));
			m_failed_once = true;
			return 0;
		}
	}
	if (scenario == 43) {
		const struct conn_patch *p = &conn405_patches[0];

		if (area == p->area && off == p->off &&
		    (value & p->mask) != p->val && !m_failed_once) {
			m_failed_once = true;
			return 0;
		}
	}
	mock_store(area, off, value);
	return 0;
}

static void mock_delay(void *ctx)
{
	(void)ctx;
}

static int mock_reset_status(void *ctx)
{
	(void)ctx;
	return m_rst;
}

static void mock_poll_delay(void *ctx)
{
	(void)ctx;
}

static void mock_chip_delay(void *ctx)
{
	(void)ctx;
}

static void mock_spi_delay(void *ctx)
{
	(void)ctx;
}

static int mock_mcu_set(void *ctx, bool asserted)
{
	(void)ctx;
	if (!asserted) {
		if (scenario == 25)
			return -EIO;
		m_rst = 0;
		return 0;
	}
	if (scenario == 28)
		return -EIO;
	m_rst = 1;
	return 0;
}

static int mock_bindings(void *ctx)
{
	(void)ctx;
	return scenario == 11 ? -ENODEV : 0;
}

static int mock_v18_snapshot(void *ctx, struct conn405_sample *s)
{
	(void)ctx;
	if (scenario == 67)
		return -EIO;
	s->req = (m_v18 >> 2) & 1;
	s->en = (m_v18 >> 1) & 1;
	s->stb = m_v18 & 1;
	s->v28 = m_v28 & 7;
	s->v33 = m_v33 & 15;
	s->vs2 = 0;
	return 0;
}

static int mock_v33_switch(void *ctx, bool on)
{
	(void)ctx;
	if (on) {
		if (scenario == 55)
			return -EIO;
		if (scenario == 56)
			return 0;
		m_v33 = 7;
		return 0;
	}
	if (scenario == 63)
		return -EIO;
	if (scenario == 64)
		return 0;
	m_v33 = 0;
	return 0;
}

static int mock_v28_switch(void *ctx, bool on)
{
	(void)ctx;
	if (on) {
		if (scenario == 57)
			return -EIO;
		if (scenario == 58)
			return 0;
		m_v28 = 7;
		return 0;
	}
	if (scenario == 61)
		return -EIO;
	if (scenario == 62)
		return 0;
	m_v28 = 0;
	return 0;
}

static int mock_rails_profile(void *ctx, u16 *w33, u16 *w28)
{
	static const u16 p33[6] = { 0, 0, 0, 1, 0, 0x300 };
	static const u16 p28[4] = { 0, 0, 1, 0 };

	(void)ctx;
	memcpy(w33, p33, sizeof(p33));
	memcpy(w28, p28, sizeof(p28));
	return 0;
}

static int mock_v18_switch(void *ctx, bool on)
{
	(void)ctx;
	if (on) {
		if (scenario == 12)
			return -EIO;
		if (scenario == 13)
			return 0;
		m_v18 = 7;
		return 0;
	}
	if (scenario == 19)
		return -EIO;
	m_v18 = 0;
	return 0;
}

static int mock_patch_emi(void *ctx, u16 adie, struct emi405_result *result)
{
	(void)ctx;
	result->mask = 0;
	if (adie != CONN405_PRIMARY)
		return -ENODEV;
	if (scenario == 72)
		return -ENOENT;
	if (scenario == 73)
		return -EBADMSG;
	if (scenario == 74) {
		result->mask = 0x1;
		return -EIO;
	}
	if (scenario == 75) {
		result->mask = 0x3;
		return -ENOMEM;
	}
	if (scenario >= 83) {
		result->mapping[0] = 0x123;
		result->mapping[1] = scenario == 83 ? 0x123 : 0x7000;
		result->mapping[2] = 0x456;
		result->mapping[3] = 0x1000;
		if (scenario == 83 || scenario == 84)
			return -EIO;
	}
	result->mask = 0xf;
	return 0;
}

static void mock_settle(void *ctx)
{
	(void)ctx;
}

static void capture405(struct conn_result *r)
{
	struct conn_hw hw = {
		.ctx = NULL, .prepare = mock_prepare, .finish = mock_finish,
		.rd_reg = mock_rd_reg, .wr_reg = mock_wr_reg,
		.delay = mock_delay, .reset_status = mock_reset_status,
		.bindings = mock_bindings, .v18_snapshot = mock_v18_snapshot,
		.v18_switch = mock_v18_switch, .settle = mock_settle,
		.v33_switch = mock_v33_switch, .v28_switch = mock_v28_switch,
		.rails_profile = mock_rails_profile,
		.patch_emi = mock_patch_emi,
		.mcu_set = mock_mcu_set, .poll_delay = mock_poll_delay,
		.chip_delay = mock_chip_delay, .spi_delay = mock_spi_delay,
	};

	run_conn405(&hw, r);
}
