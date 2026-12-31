// SPDX-License-Identifier: GPL-2.0-only
/* Проверка асинхронного события LE через настоящий сокет HCI. */
#include <sys/socket.h>
#include <stdint.h>
#include <poll.h>
#include <stdio.h>
#include <unistd.h>

struct hci_address {
	uint16_t family, dev, channel;
};
struct hci_filter {
	uint32_t type_mask, event_mask[2];
	uint16_t opcode;
};

int main(void)
{
	struct hci_address addr = { 31, 0, 0 };
	struct hci_filter filter = { 1U << 4, { 1U << 14, 1U << 30 }, 0 };
	const uint8_t command[] = { 1, 0x0c, 0x20, 2, 1, 0 };
	struct pollfd pfd;
	int s = socket(31, SOCK_RAW, 1);
	int complete = 0, advertisement = 0;

	if (s < 0)
		return 1;
	if (bind(s, (struct sockaddr *)&addr, sizeof(addr)) ||
	    setsockopt(s, 0, 2, &filter, sizeof(filter)) ||
	    write(s, command, sizeof(command)) != sizeof(command)) {
		perror("HCI scan");
		close(s);
		return 1;
	}
	pfd.fd = s;
	pfd.events = POLLIN;
	for (int i = 0; i < 30 && !(complete && advertisement); i++) {
		uint8_t data[260];
		ssize_t n;

		if (poll(&pfd, 1, 100) <= 0)
			continue;
		n = read(s, data, sizeof(data));
		if (n >= 7 && data[0] == 4 && data[1] == 0x0e &&
		    data[4] == 0x0c && data[5] == 0x20 && data[6] == 0)
			complete = 1;
		if (n == 15 && data[0] == 4 && data[1] == 0x3e &&
		    data[3] == 2 && data[4] == 1 && data[7] == 1 &&
		    data[12] == 6 && data[14] == 0xc0)
			advertisement = 1;
	}
	close(s);
	if (!(complete && advertisement))
		fprintf(stderr, "HCI scan: complete=%d advertisement=%d\n",
			complete, advertisement);
	return !(complete && advertisement);
}
