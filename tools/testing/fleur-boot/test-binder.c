// SPDX-License-Identifier: GPL-2.0-only
#include <errno.h>
#include <fcntl.h>
#include <linux/android/binderfs.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <unistd.h>

int main(void)
{
	static const char *const names[] = {"binder", "hwbinder", "vndbinder"};
	int control = open("/dev/binderfs/binder-control", O_RDONLY | O_CLOEXEC);
	unsigned int i;

	if (control < 0) {
		perror("binder-control");
		return 1;
	}
	for (i = 0; i < sizeof(names) / sizeof(names[0]); i++) {
		struct binderfs_device dev = {0};
		struct binder_version version = {0};
		struct stat st;
		char path[sizeof("/dev/binderfs/vndbinder")];
		int fd;

		strncpy(dev.name, names[i], sizeof(dev.name) - 1);
		/* Статические устройства уже могут присутствовать в binderfs. */
		if (ioctl(control, BINDER_CTL_ADD, &dev) < 0 && errno != EEXIST) {
			perror("BINDER_CTL_ADD");
			return 1;
		}
		snprintf(path, sizeof(path), "/dev/binderfs/%s", names[i]);
		if (stat(path, &st) < 0 || !S_ISCHR(st.st_mode)) {
			perror(path);
			return 1;
		}
		fd = open(path, O_RDONLY | O_CLOEXEC);
		if (fd < 0 || ioctl(fd, BINDER_VERSION, &version) < 0 ||
		    version.protocol_version != BINDER_CURRENT_PROTOCOL_VERSION) {
			perror("BINDER_VERSION");
			return 1;
		}
		close(fd);
	}
	close(control);
	puts("FLEUR_BINDER_QEMU_OK");
	return 0;
}
