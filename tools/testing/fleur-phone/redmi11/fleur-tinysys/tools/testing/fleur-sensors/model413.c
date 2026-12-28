// SPDX-License-Identifier: GPL-2.0-only
/* Только QEMU virt. Ни импорта, ни регистрации реального SCP нет. */
#include <linux/iio/iio.h>
#include <linux/module.h>
#include <linux/of.h>
#include "nano415.h"
#include "fixture.h"

static struct iio_dev *imu;
static struct nano_sample sample;
static char sensor_name[N_NAME];
static unsigned int fault;
module_param(fault, uint, 0400);

/* Формат генерируется независимо от констант декодера. Заголовок
 * содержит восемь резервных байтов, которые нельзя считать данными. */
static int inject_ipi(struct scp415_state *s, u32 ipi, const u8 *data, size_t n)
{
	u8 slot[288] = {0};

	if (n > sizeof(slot) - 16)
		return -EMSGSIZE;
	put_unaligned_le32(fault == 33 ? 0 : ipi, slot);
	put_unaligned_le32(fault == 34 ? 273 : fault == 37 ? 0 : n, slot + 4);
	memset(slot + 8, 0xa5, 8);
	memcpy(slot + 16, data, n);
	return scp422_event(s, fault == 35 ? 0x6e0 : 0x5c0, slot,
			    fault == 36 ? 15 : sizeof(slot));
}

static int start_hub(void)
{
	struct scp415_map m = {
		.lk = 0x9fc00000, .lk_size = 0x300000,
		.share = 0x60000000, .share_size = 0x320000, .sens = 0x60038200,
		.lk_nomap = true, .share_nomap = true, .exclusive = true,
		.clocks = true, .dvfs = true, .emi7 = true,
	};
	struct scp415_state state;
	u8 tx[N_FRAME], fifo[16], size[4], msg[N_FRAME];
	int ret;

	switch (fault) {
	case 6: m.lk = 0; break;
	case 7: m.share = m.lk; break;
	case 8: m.share += 4; break;
	case 9: m.sens = m.share + 0x220004; break;
	case 10: m.emi7 = false; break;
	case 11: m.exclusive = false; break;
	case 12: m.clocks = false; break;
	case 13: m.dvfs = false; break;
	case 14: m.share_nomap = false; break;
	}
	ret = scp415_begin(&state, &m);
	if (ret)
		return ret;
	put_unaligned_le32(fault == 15 ? 0x80000 : 0xc0000, size);
	memcpy(msg, init_event, sizeof(msg));
	if (fault == 16)
		msg[2] = 1;
	/* READY и INIT_DONE могут прийти в обратном порядке. */
	if (fault == 23) {
		ret = inject_ipi(&state, 8, msg, sizeof(msg));
		if (ret)
			return ret;
	}
	if (fault != 17) {
		ret = inject_ipi(&state, 12, size, sizeof(size));
		if (ret)
			return ret;
	}
	if (fault != 18 && fault != 23) {
		ret = inject_ipi(&state, 8, msg, sizeof(msg));
		if (ret)
			return ret;
	}
	ret = scp415_config(&state, fifo, tx);
	if (ret)
		return ret;
	if (memcmp(tx, config_request, N_FRAME) || get_unaligned_le32(fifo) ||
	    get_unaligned_le32(fifo + 4) || get_unaligned_le32(fifo + 8) != 1048520)
		return -EPROTO;
	memset(msg, 0, sizeof(msg));
	msg[1] = N_CFG;
	msg[2] = fault == 19;
	return nano_header(msg, sizeof(msg), N_CFG);
}

static int enable_accel(void)
{
	u8 pkt[34], ack[14], reply[15], result = fault != 22;
	int ret;

	nano415_enable(pkt, 73, 1, 50);
	if (memcmp(pkt + 10, config_command, 20) ||
	    get_unaligned_le32(pkt + 30) != 0x891857c8)
		return -EPROTO;
	nano415_packet(ack, 73, fault == 24 ? 1 : 0, NULL, 0);
	ret = nano415_reply(ack, sizeof(ack), 73, true);
	if (ret)
		return ret;
	nano415_packet(reply, fault == 20 ? 72 : 73, N_WRITE, &result, 1);
	if (fault == 21)
		reply[10] ^= 1;
	return nano415_reply(reply, sizeof(reply), 73, false);
}

static int exchange(bool info, u8 *rx)
{
	u8 request[N_FRAME];

	nano_request(request, info);
	if (memcmp(request, info ? info_request : data_request, N_FRAME))
		return -EPROTO;
	if (fault == 1)
		return -EHOSTDOWN;
	if (fault == 2)
		return -ETIMEDOUT;
	memcpy(rx, info ? info_response : data_response, N_FRAME);
	if (fault == 3 && info)
		rx[4] = 1;
	if (fault == 4 && !info)
		rx[2] = 1;
	if (fault == 5 && !info)
		return N_FRAME - 1;
	return N_FRAME;
}

static int fifo_test(void)
{
	u8 buf[16 + 4 * 44] = {};
	u8 *data = buf + 16;
	u32 wp = 2 * 44;

	/* Новая запись в конце, чужой датчик в начале, затем ускорение.
	 * В третьей записи уже виден следующий интервал, читать его рано. */
	put_unaligned_le32(3 * 44, buf);
	put_unaligned_le32(3 * 44, buf + 4);
	put_unaligned_le32(4 * 44, buf + 8);
	data[0] = 1;
	memcpy(data + 3 * 44, data_response + 4, 44);
	put_unaligned_le64(sample.timestamp + 1, data + 3 * 44 + 4);
	memcpy(data + 44, data_response + 4, 44);
	put_unaligned_le64(sample.timestamp + 2, data + 44 + 4);
	put_unaligned_le32(412, data + 44 + 12);
	switch (fault) {
	case 25: wp++; break;
	case 26: put_unaligned_le32(5 * 44, buf + 8); break;
	case 27: put_unaligned_le64(sample.timestamp, data + 44 + 4); break;
	case 28: wp = 3 * 44; break;
	case 29: put_unaligned_le32(5 * 44, buf); break;
	case 30: put_unaligned_le32(0, buf); wp = 44; break;
	case 31: wp = 4 * 44; break;
	}
	return nano_fifo(buf, sizeof(buf), wp, &sample);
}

static int read_axis(struct iio_dev *dev, const struct iio_chan_spec *channel,
		     int *val, int *val2, long mask)
{
	switch (mask) {
	case IIO_CHAN_INFO_SCALE:
		*val = 0;
		*val2 = 1000;
		return IIO_VAL_INT_PLUS_MICRO;
	case IIO_CHAN_INFO_RAW:
		if (channel->address >= ARRAY_SIZE(sample.axis))
			return -EINVAL;
		*val = sample.axis[channel->address];
		return IIO_VAL_INT;
	default:
		return -EINVAL;
	}
}

#define AXIS(kind, n) { .type = IIO_ACCEL, .modified = 1, .channel2 = IIO_MOD_##kind, \
	.address = n, .info_mask_separate = BIT(IIO_CHAN_INFO_RAW), \
	.info_mask_shared_by_type = BIT(IIO_CHAN_INFO_SCALE) }
static const struct iio_chan_spec channels[] = { AXIS(X, 0), AXIS(Y, 1), AXIS(Z, 2) };
static const struct iio_info ops = { .read_raw = read_axis };

static int __init sensor_init(void)
{
	u8 rx[N_FRAME];
	int ret;

	if (!of_machine_is_compatible("linux,dummy-virt") || fault > 37)
		return -ENODEV;
	ret = start_hub();
	if (ret)
		goto reject;
	ret = exchange(true, rx);
	if (ret >= 0)
		ret = nano_name(rx, ret, sensor_name);
	if (ret)
		goto reject;
	ret = enable_accel();
	if (ret)
		goto reject;
	ret = exchange(false, rx);
	if (ret >= 0)
		ret = nano_decode(rx, ret, &sample);
	if (ret)
		goto reject;
	if (fault >= 25) {
		ret = fifo_test();
		if (ret)
			goto reject;
	}
	/* Один снимок во всех трёх атрибутах, без подмены данных телефона. */
	imu = iio_device_alloc(NULL, 0);
	if (!imu)
		return -ENOMEM;
	imu->name = sensor_name;
	imu->info = &ops;
	imu->modes = INDIO_DIRECT_MODE;
	imu->channels = channels;
	imu->num_channels = ARRAY_SIZE(channels);
	ret = iio_device_register(imu);
	if (ret)
		iio_device_free(imu);
	return ret;
reject:
	pr_info("NANO413_REJECT fault=%u err=%d\n", fault, ret);
	return ret;
}

static void __exit sensor_exit(void)
{
	iio_device_unregister(imu);
	iio_device_free(imu);
}

module_init(sensor_init);
module_exit(sensor_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur NanoHub IIO model for QEMU virt only");
