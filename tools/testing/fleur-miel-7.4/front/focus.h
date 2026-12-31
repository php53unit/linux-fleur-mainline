/* SPDX-License-Identifier: GPL-2.0-only */
#include "stream.h"
static struct controls want;
static struct metadata meta;
/* После повторного VIBR_OC доступ к регулятору и приводу исключён из сборки. */
#if defined(MIEL_REAR) && defined(MIEL_AUTOFOCUS)
#include "vcm-power.h"
static bool lens_on;
static int read_reg(struct board *b, struct i2c_adapter *bus, u8 dev, u16 reg,
		    u8 *data, u16 len);

/* DW9800V на I²C8, семибитный адрес. EEPROM здесь недоступна для записи. */
static int move_vcm(u8 reg, unsigned int value)
{
	u8 data[] = { reg, reg == 3 ? value >> 8 : value, value };
	struct i2c_msg m = { .addr = 0x0c, .buf = data, .len = reg == 3 ? 3 : 2 };
	int rc;

	if (!display_on(board_live))
		return -EHOSTDOWN;
	rc = i2c_transfer(bus_live, &m, 1);
	if (rc != 1)
		pr_warn("VCM register %02x write rc=%d\n", reg, rc);
	return rc == 1 ? 0 : -EIO;
}

static int vcm_read(u8 reg, u8 *val)
{
	struct i2c_msg m[] = {
		{ .addr = 0x0c, .len = 1, .buf = &reg },
		{ .addr = 0x0c, .flags = I2C_M_RD, .len = 1, .buf = val }
	};

	if (!display_on(board_live))
		return -EHOSTDOWN;
	if (i2c_transfer(bus_live, m, 1) != 1 ||
	    i2c_transfer(bus_live, m + 1, 1) != 1) {
		pr_warn("VCM read failed reg=%02x\n", reg);
		return -EIO;
	}
	return 0;
}

/* Команда по I²C может быть принята до окончания предыдущего шага.
 * Не выдаём следующую, пока привод не подтвердит обе части кода. */
static int position(int dest)
{
	u8 hi, lo;
	int ret, next, n, actual;

	if (dest < 336 || dest > 836 || !lens_healthy())
		return -EIO;
	while (meta.position != dest) {
		next = clamp((int)meta.position + clamp(dest - (int)meta.position, -50, 50),
			     336, 836);
		ret = move_vcm(3, next);
		if (ret)
			return ret;
		usleep_range(13000, 14800);
		for (n = 0; n < 6; n++) {
			if (vcm_read(3, &hi) || vcm_read(4, &lo))
				return -EIO;
			actual = ((hi & 3) << 8) | lo;
			if (actual == next)
				break;
			usleep_range(2400, 2800);
		}
		meta.position = actual;
		if (actual != next) {
			pr_warn("VCM expected=%d observed=%d\n", next, actual);
			return -EIO;
		}
		if (!lens_healthy())
			return -EIO;
	}
	usleep_range(4500, 6000);
	return 0;
}

static void init_lens(void)
{
	static const u8 init[][2] = { {2, 1}, {2, 0}, {2, 2}, {6, 0x40}, {7, 0x0b} };
	u8 valid, a[2], b[2], hi, lo;
	int i, far, near;

	/* Поля AFInf и AFMacro из XiaoMiDoCamCal2AGain, старший байт первым. */
	if (read_reg(board_live, bus_live, 0x51, 0x27, &valid, 1) || valid != 1 ||
	    read_reg(board_live, bus_live, 0x51, 0x31, a, 2) ||
	    read_reg(board_live, bus_live, 0x51, 0x2d, b, 2))
		return;
	far = a[0] * 256 + a[1];
	near = b[0] * 256 + b[1];
	pr_info("DW9800V AFInf=%d AFMacro=%d\n", far, near);
	if (far != 336 || near != 836 || !display_on(board_live))
		return;
	if (lens_on_supply()) {
		pr_warn("VIBR unavailable, fixed focus only\n");
		return;
	}
	for (i = 0; i < ARRAY_SIZE(init); ++i) {
		if (move_vcm(init[i][0], init[i][1]))
			return;
		if (i == 1 || i == 4)
			usleep_range(2100, 2600);
	}
	if (vcm_read(3, &hi) || vcm_read(4, &lo))
		return;
	meta.position = ((hi & 3) << 8) | lo;
	lens_on = true;
	if (position(far))
		return;
	meta.far_dac = far;
	meta.near_dac = near;
}

static void park_lens(void)
{
	if (lens_on && vcm_held && !vcm_blocked && display_on(board_live)) {
		/* Заводская точка покоя 512. При парковке шаг не более 50. */
		int ret = position(512);
		pr_info("lens park=%u rc=%d\n", meta.position, ret);
	}
	lens_on = false;
	lens_off();
}
#else
static void init_lens(void) {}
static void park_lens(void) {}
#endif

static int apply_controls(void)
{
	u32 gain = want.gain, lines = want.lines;
	int ret = 0;

	if (lines && gain && (lines != meta.lines || gain != meta.gain)) {
#ifdef MIEL_REAR
		ret = write_sensor(0x0202, lines);
		if (!ret)
			ret = write_sensor(0x0204, gain);
#else
		u32 code = 1024 - DIV_ROUND_CLOSEST(32768U, gain);
		ret = write_sensor(0x0104, 1);
		if (!ret)
			ret = write_sensor(0x0202, lines >> 8);
		if (!ret)
			ret = write_sensor(0x0203, lines & 255);
		if (!ret)
			ret = write_sensor(0x0204, code >> 8);
		if (!ret)
			ret = write_sensor(0x0205, code & 255);
		if (write_sensor(0x0104, 0))
			ret = -EIO;
#endif
		if (ret)
			return ret;
		meta.lines = lines;
		meta.gain = gain;
	}
#if defined(MIEL_REAR) && defined(MIEL_AUTOFOCUS)
	if (meta.near_dac && !lens_healthy()) {
		lens_on = false;
		meta.far_dac = meta.near_dac = 0;
	}
	if (meta.near_dac && want.focus) {
		int target = meta.far_dac + (want.focus - 1) *
			(meta.near_dac - meta.far_dac) / 1000;
		if (target != meta.position && position(target)) {
			pr_warn("VCM readback error, disabling AF for this session\n");
			park_lens();
			meta.far_dac = meta.near_dac = 0;
		}
	}
#endif
	return 0;
}
