#include <sys/socket.h>
#include <fcntl.h>
#include <dirent.h>
#include <stdlib.h>
#include <linux/rfkill.h>
#include <sys/ioctl.h>
#include <stdint.h>
#include <errno.h>
#include <stdio.h>
#include <unistd.h>
#include <string.h>
struct info {
	uint16_t id; char name[8]; unsigned char addr[6]; uint32_t flags;
	uint8_t type, features[8]; uint32_t pkt_type, link_policy, link_mode;
	uint16_t acl_mtu, acl_pkts, sco_mtu, sco_pkts; uint32_t stats[10];
};
/* Проверяем тот же интерфейс rfkill, который использует плитка Phosh. */
static int bluetooth_rfkill_index(void)
{
	DIR *dir = opendir("/sys/class/rfkill");
	struct dirent *entry;
	int index = -1;

	if (!dir)
		return -1;
	while ((entry = readdir(dir))) {
		char path[128], type[32] = {0};
		FILE *f;
		unsigned int n;

		if (sscanf(entry->d_name, "rfkill%u", &n) != 1)
			continue;
		snprintf(path, sizeof(path), "/sys/class/rfkill/rfkill%u/type", n);
		f = fopen(path, "r");
		if (!f)
			continue;
		if (fgets(type, sizeof(type), f) && !strcmp(type, "bluetooth\n"))
			index = n;
		fclose(f);
		if (index >= 0)
			break;
	}
	closedir(dir);
	return index;
}

static int set_bluetooth_block(int index, int blocked)
{
	struct rfkill_event event = {
		.idx = index, .type = RFKILL_TYPE_BLUETOOTH,
		.op = RFKILL_OP_CHANGE, .soft = blocked,
	};
	char path[128];
	int fd = open("/dev/rfkill", O_RDWR | O_CLOEXEC);
	int ret;
	FILE *f;

	if (fd < 0)
		return -1;
	ret = write(fd, &event, sizeof(event)) == sizeof(event) ? 0 : -1;
	close(fd);
	if (ret)
		return ret;
	snprintf(path, sizeof(path), "/sys/class/rfkill/rfkill%d/soft", index);
	f = fopen(path, "r");
	if (!f)
		return -1;
	ret = fgetc(f) == '0' + blocked ? 0 : -1;
	fclose(f);
	return ret;
}

int main(void)
{
	struct info i;
	int s = socket(31, SOCK_RAW, 1);
	if (s < 0) return 1;
	memset(&i, 0, sizeof(i));
	int up = ioctl(s, _IOW('H', 201, int), 0);
	if (up < 0 && errno != EALREADY) { perror("HCIDEVUP"); return 1; }
	int ret = ioctl(s, _IOR('H', 211, int), &i);
	if (ret || !(i.flags & 1)) { close(s); return 1; }
	int index = bluetooth_rfkill_index();
	if (index < 0 || set_bluetooth_block(index, 1) ||
	    set_bluetooth_block(index, 0)) {
		fprintf(stderr, "Bluetooth rfkill failed\n");
		close(s);
		return 1;
	}
	up = ioctl(s, _IOW('H', 201, int), 0);
	if (up < 0 && errno != EALREADY) { perror("HCIDEVUP after rfkill"); close(s); return 1; }
	memset(&i, 0, sizeof(i));
	ret = ioctl(s, _IOR('H', 211, int), &i);
	close(s);
	return ret || !(i.flags & 1);
}
