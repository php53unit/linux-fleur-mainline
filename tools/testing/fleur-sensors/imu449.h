/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef FLEUR_IMU449_H
#define FLEUR_IMU449_H
#include <linux/iio/iio.h>
#include <linux/jiffies.h>
#include <linux/spinlock.h>
#include "nano415.h"

enum { IMU_ACCEL, IMU_GYRO, IMU_COUNT, FIFO_CAP = (SZ_1M - 16) / 44 * 44 };
static const u8 imu_handle[IMU_COUNT] = { 0, 3 };

struct imu_pair {
	spinlock_t lock;
	struct nano_sample sample[IMU_COUNT];
	unsigned long arrival[IMU_COUNT];
	bool fault;
};

/* Сначала разбираем всю порцию. Ошибка второй оси или второго датчика
 * не должна менять данные, уже доступные приложениям. */
static int imu_accept(struct nano_sample samples[], const u8 *rec)
{
	struct nano_sample *s;
	u64 stamp;
	int i;

	if (rec[1] || (rec[0] != 0 && rec[0] != 3))
		return 0;
	s = &samples[rec[0] == 3];
	stamp = get_unaligned_le64(rec + 4);
	if (!stamp || stamp <= s->timestamp)
		return -ESTALE;
	for (i = 0; i < 3; ++i)
		s->axis[i] = (s32)get_unaligned_le32(rec + 12 + i * 4);
	s->timestamp = stamp;
	return 0;
}

static int imu_bounds(u32 rp, u32 wp, u32 bytes)
{
	return bytes != FIFO_CAP || rp > bytes || wp > bytes ||
		rp % 44 || wp % 44 ? -ERANGE : 0;
}

static void imu_publish(struct imu_pair *imu, const struct nano_sample *batch)
{
	int i;

	guard(spinlock_irqsave)(&imu->lock);
	for (i = 0; i < IMU_COUNT; ++i) {
		if (batch[i].timestamp > imu->sample[i].timestamp) {
			imu->sample[i] = batch[i];
			imu->arrival[i] = jiffies;
		}
	}
}

static bool imu_fresh(const struct imu_pair *imu, int i)
{
	return !imu->fault && imu->sample[i].timestamp &&
		time_before(jiffies, imu->arrival[i] + msecs_to_jiffies(500));
}

static int imu_read(struct iio_dev *indio, const struct iio_chan_spec *ch,
		    int *val, int *val2, long mask)
{
	struct imu_pair *imu = iio_device_get_drvdata(indio);
	int idx = ch->type == IIO_ANGL_VEL;

	if (mask == IIO_CHAN_INFO_SCALE) {
		/* Делители Xiaomi accelhub и gyrohub, единицы м/с² и рад/с. */
		*val = 1;
		*val2 = idx ? 7505747 : 1000;
		return IIO_VAL_FRACTIONAL;
	}
	if (mask != IIO_CHAN_INFO_RAW || ch->address > 2)
		return -EINVAL;
	guard(spinlock_irqsave)(&imu->lock);
	if (!imu_fresh(imu, idx))
		return -ENODATA;
	*val = imu->sample[idx].axis[ch->address];
	return IIO_VAL_INT;
}

#define IMU_AXIS(t, a, i) { .type = (t), .modified = 1, .channel2 = (a), \
	.address = (i), .info_mask_separate = BIT(IIO_CHAN_INFO_RAW), \
	.info_mask_shared_by_type = BIT(IIO_CHAN_INFO_SCALE) }
static const struct iio_chan_spec imu_axes[] = {
	IMU_AXIS(IIO_ACCEL, IIO_MOD_X, 0), IMU_AXIS(IIO_ACCEL, IIO_MOD_Y, 1),
	IMU_AXIS(IIO_ACCEL, IIO_MOD_Z, 2), IMU_AXIS(IIO_ANGL_VEL, IIO_MOD_X, 0),
	IMU_AXIS(IIO_ANGL_VEL, IIO_MOD_Y, 1), IMU_AXIS(IIO_ANGL_VEL, IIO_MOD_Z, 2),
};
static const struct iio_info imu_info = { .read_raw = imu_read };

static int imu_register(struct device *dev, struct imu_pair *imu, const char *name)
{
	struct iio_dev *indio;

	scoped_guard(spinlock_irqsave, &imu->lock) {
		if (!imu_fresh(imu, 0) || !imu_fresh(imu, 1))
			return -ENODATA;
	}
	indio = devm_iio_device_alloc(dev, 0);
	if (!indio)
		return -ENOMEM;
	iio_device_set_drvdata(indio, imu);
	indio->name = name;
	indio->modes = INDIO_DIRECT_MODE;
	indio->channels = imu_axes;
	indio->num_channels = ARRAY_SIZE(imu_axes);
	indio->info = &imu_info;
	return devm_iio_device_register(dev, indio);
}

static void imu_command(u8 pkt[34], u32 seq, int idx)
{
	nano415_enable(pkt, seq);
	if (idx == IMU_GYRO) {
		pkt[26] = imu_handle[idx] + 1;
		put_unaligned_le32(nano415_crc(pkt, 30), pkt + 30);
	}
}

static int imu_layout(const struct scp415_map *m)
{
	if (!m->lk_nomap || !m->share_nomap)
		return -EACCES;
	if (m->lk != 0x9fc00000 || m->lk_size != 0x300000 ||
	    m->share < 0x50000000 || m->share > 0x90000000 - 0x320000 ||
	    m->share_size != 0x320000 || (m->share & 0xffffff) ||
	    m->sens != m->share)
		return -ERANGE;
	return 0;
}

/* В записи LK адреса абсолютные. Не используем её как указатель. */
static bool imu_lk_range(u32 start, u32 size)
{
	return start >= 0x9fc00000 && size && (u64)start + size <= 0x9ff00000;
}

static int imu_handoff(const u32 *info)
{
	/* LK MT6781 без CM4_A_dram оставляет struct_size из loader (0)
	 * и записывает -1 вместо длины. Принимаем только проверенную карту
	 * Fleur с двумя кэшами по 8 КиБ. Адрес DRAM не разыменовываем. */
	static const u32 fleur_v01[] = {
		0x9fc00000, 0x438, 0x9fc00800, 0xc0000 - 0x800 - 2 * SZ_8K,
		0x9fd00000, U32_MAX, 0, 0,
	};

	if (!imu_lk_range(info[0], info[1]) || !imu_lk_range(info[2], info[3]))
		return -EPROTO;
	if (!info[7])
		return memcmp(info, fleur_v01, sizeof(fleur_v01)) ? -EPROTO : 0;
	if (info[7] < 32 || info[7] > 0x5c0 - 0x400 || info[7] % 4)
		return -EPROTO;
	if (info[5] && (!imu_lk_range(info[4], info[5]) ||
	    (info[6] && !imu_lk_range(info[6], info[5]))))
		return -ERANGE;
	return 0;
}
#endif
