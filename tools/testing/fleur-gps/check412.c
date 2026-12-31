// SPDX-License-Identifier: GPL-2.0-only
/* Только для mock_kernel411. На железе тестовые пакеты не отправляем. */
#include <assert.h>
#include <fcntl.h>
#include <errno.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <poll.h>
#include <unistd.h>

static int state(const char *name)
{
	char path[160];
	int value;
	FILE *f;

	snprintf(path, sizeof(path), "/sys/module/mock_kernel411/parameters/%s", name);
	f = fopen(path, "r");
	assert(f && fscanf(f, "%d", &value) == 1);
	fclose(f);
	return value;
}

static void echo_port(int fd, const char *value)
{
	struct pollfd p = { .fd = fd, .events = POLLIN };
	char buf[120];
	ssize_t size = strlen(value);

	assert(write(fd, value, size) == size);
	assert(poll(&p, 1, 1000) == 1 && p.revents == POLLIN);
	assert(read(fd, buf, sizeof(buf)) == size && !memcmp(value, buf, size));
	assert(read(fd, buf, sizeof(buf)) == -1 && errno == EAGAIN);
}

int main(void)
{
	int fault = state("gps_fault"), flags = O_RDWR | O_NONBLOCK;
	int l1 = open("/dev/stpgps", flags);
	int l5, err = errno;
	unsigned int version;

	if (fault && fault <= 3) {
		assert(l1 < 0 && err == (fault == 1 ? EPROTO :
		       fault == 2 ? ETIMEDOUT : ENODEV));
		assert(state("gps_mask") == 0);
		assert(open("/dev/stpgps2", flags) < 0 &&
		       errno == (fault == 3 ? ENODEV : EIO));
		printf("GPS412_REJECT_OK fault=%d\n", fault);
		return 0;
	}
	assert(l1 >= 0 && state("pin_mask") == 4 && state("gps_mask") == 4);
	assert(open("/dev/stpgps", flags) < 0 && errno == EBUSY);
	assert(!ioctl(l1, 7, &version) && version == 0x8a00);
	assert(!ioctl(l1, 8, &version) && version == 0x8a01);
	assert(ioctl(l1, 7, NULL) < 0 && errno == EFAULT);
	assert(ioctl(l1, 8, NULL) < 0 && errno == EFAULT);
	assert(ioctl(l1, 22, 0) < 0 && errno == ENOTTY);
	assert(ioctl(l1, ~0U, 0) < 0 && errno == ENOTTY);
	assert(ioctl(l1, 11, 0) == 1 && ioctl(l1, 13, 0) == 0);
	assert(ioctl(l1, 12, 0) < 0 && errno == ENOTTY);
	l5 = open("/dev/stpgps2", flags);
	if (state("mock_adie420") == 0x6631) {
		assert(l5 < 0 && errno == ENOENT);
		assert(open("/dev/stpgps", O_RDONLY | O_NONBLOCK) < 0 && errno == EBUSY);
		echo_port(l1, "L1 MT6631");
		assert(!state("l5_requests420"));
		assert(!close(l1) && !state("gps_mask") && !state("pin_mask"));
		puts("GPS420_MT6631_L1_ONLY");
		return 0;
	}
	if (fault == 4) {
		assert(l5 < 0 && errno == EREMOTEIO);
		assert(state("gps_mask") == 4 && state("pin_mask") == 4);
		assert(open("/dev/stpgps2", flags) < 0 && errno == EREMOTEIO);
		echo_port(l1, "L1 after L5 reject");
		assert(!close(l1) && !state("gps_mask") && !state("pin_mask"));
		l1 = open("/dev/stpgps", flags);
		assert(l1 >= 0 && !close(l1));
		puts("GPS416_L1_RETAINED");
		return 0;
	}
	if (fault >= 5) {
		assert(l5 < 0 && errno == EPROTO);
		assert(write(l1, "L1", 2) == -1 && errno == EIO);
		close(l1);
		/* После повреждённого ответа OFF не подтверждён. Занятый
		 * канал остаётся у владельца и не может быть открыт снова. */
		assert(state("gps_mask") == 4 && state("pin_mask") == 68);
		assert(open("/dev/stpgps", flags) < 0 && errno == EBUSY);
		assert(open("/dev/stpgps2", flags) < 0 && errno == EIO);
		return 0;
	}
	assert(l5 >= 0 && state("gps_mask") == 68 && state("pin_mask") == 68);
	echo_port(l1, "L1");
	echo_port(l5, "L5");
	assert(!close(l1) && state("gps_mask") == 64 && state("pin_mask") == 64);
	echo_port(l5, "L5 solo");
	assert(!close(l5) && !state("gps_mask") && !state("pin_mask"));
	l5 = open("/dev/stpgps2", flags);
	assert(l5 >= 0);
	echo_port(l5, "L5 first");
	assert(!close(l5) && !state("gps_mask"));
	puts("GPS412_L1_L5_OK");
	return 0;
}
