// SPDX-License-Identifier: GPL-2.0-only
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/syscall.h>
#include <unistd.h>

int main(void)
{
	char buf[256] = {};
	int fd, err, regions = 0;

	if (getpid() != 1)
		return 1;
	if (mount("sysfs", "/sys", "sysfs", 0, NULL))
		goto out;
	fd = open("/memory.ko", O_RDONLY);
	if (fd < 0)
		goto out;
	err = syscall(SYS_finit_module, fd, "", 0) ? errno : 0;
	close(fd);
	fd = open("/sys/module/miel_wmt_memory/parameters/regions", O_RDONLY);
	if (fd >= 0) {
		if (read(fd, buf, sizeof(buf) - 1) > 0)
			regions = !!strstr(buf, "source=virt ") && !!strstr(buf, "emi=unknown");
		close(fd);
	}
	if (!err && syscall(SYS_delete_module, "miel_wmt_memory", O_NONBLOCK))
		goto out;
	printf("V271 errno=%d regions=%d\n", err, regions);
	fflush(stdout);
out:
	reboot(RB_POWER_OFF);
	return 1;
}
