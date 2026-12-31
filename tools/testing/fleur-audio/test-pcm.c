// SPDX-License-Identifier: GPL-2.0-only
/* Проверка PCM API на snd-dummy в QEMU. Она не проверяет физический AFE. */
#include <sound/asound.h>
#include <sys/ioctl.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "../../../sound/soc/mediatek/mt6781/mt6781-rate.h"

static void fail(const char *what)
{
	perror(what);
	exit(1);
}

static void mask(struct snd_pcm_hw_params *p, unsigned int id, unsigned int value)
{
	struct snd_mask *m = &p->masks[id - SNDRV_PCM_HW_PARAM_FIRST_MASK];

	memset(m, 0, sizeof(*m));
	m->bits[value / 32] = 1U << (value % 32);
}

static void interval(struct snd_pcm_hw_params *p, unsigned int id, unsigned int value)
{
	struct snd_interval *i = &p->intervals[id - SNDRV_PCM_HW_PARAM_FIRST_INTERVAL];

	memset(i, 0, sizeof(*i));
	i->min = i->max = value;
	i->integer = 1;
}

static void test_stream(const char *path, int capture)
{
	struct snd_pcm_hw_params p;
	int16_t samples[2048] = { 0 };
	int fd = open(path, capture ? O_RDONLY : O_WRONLY);
	ssize_t n;

	if (fd < 0)
		fail(path);
	memset(&p, 0, sizeof(p));
	memset(p.masks, 0xff, sizeof(p.masks));
	for (unsigned int i = 0; i < sizeof(p.intervals) / sizeof(p.intervals[0]); i++)
		p.intervals[i].max = UINT32_MAX;
	p.rmask = UINT32_MAX;
	mask(&p, SNDRV_PCM_HW_PARAM_ACCESS, SNDRV_PCM_ACCESS_RW_INTERLEAVED);
	mask(&p, SNDRV_PCM_HW_PARAM_FORMAT, SNDRV_PCM_FORMAT_S16_LE);
	mask(&p, SNDRV_PCM_HW_PARAM_SUBFORMAT, SNDRV_PCM_SUBFORMAT_STD);
	interval(&p, SNDRV_PCM_HW_PARAM_CHANNELS, 2);
	interval(&p, SNDRV_PCM_HW_PARAM_RATE, 48000);
	interval(&p, SNDRV_PCM_HW_PARAM_PERIOD_SIZE, 1024);
	interval(&p, SNDRV_PCM_HW_PARAM_PERIODS, 4);
	interval(&p, SNDRV_PCM_HW_PARAM_BUFFER_SIZE, 4096);
	if (ioctl(fd, SNDRV_PCM_IOCTL_HW_PARAMS, &p) < 0)
		fail("HW_PARAMS");
	if (ioctl(fd, SNDRV_PCM_IOCTL_PREPARE) < 0)
		fail("PREPARE");
	if (capture) {
		if (ioctl(fd, SNDRV_PCM_IOCTL_START) < 0)
			fail("START");
		n = read(fd, samples, sizeof(samples));
	} else {
		n = write(fd, samples, sizeof(samples));
	}
	if (n != sizeof(samples)) {
		fprintf(stderr, "Неполный PCM: %zd\n", n);
		exit(1);
	}
	if (ioctl(fd, SNDRV_PCM_IOCTL_DROP) < 0)
		fail("DROP");
	close(fd);
}

int main(void)
{
	if (mt6781_rate_code(48000) != 10 || mt6781_rate_code(12345) >= 0)
		return 1;
	test_stream("/dev/snd/pcmC0D0p", 0);
	test_stream("/dev/snd/pcmC0D0c", 1);
	puts("MIEL_AUDIO_PCM_OK");
	return 0;
}
