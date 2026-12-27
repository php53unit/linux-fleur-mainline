// SPDX-License-Identifier: GPL-2.0-only
/* Только модель BTIF. Команда Write Local Name имеет 248 байт параметров. */
#include <sys/socket.h>
#include <stdint.h>
#include <unistd.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>

#define P "/sys/module/mock_kernel411/parameters/"
struct address { uint16_t family, dev, channel; };
struct filter { uint32_t mask, events[2]; uint16_t opcode; };

static void read_value(const char *path, char *s)
{
	FILE *f = fopen(path, "r");

	assert(f && fgets(s, 160, f));
	fclose(f);
}

int main(int argc, char **argv)
{
	const struct address addr = { 31, 0, 0 };
	struct filter filter = { 1U << 4, {1U << 14, 0}, 0x0c13 };
	unsigned char cmd[252] = { 1, 0x13, 0x0c, 248, 'i', 'm', 'u' };
	unsigned char event[260];
	char text[160], gps[160];
	unsigned int fault;
	int s;
	FILE *f;

	assert(argc == 2 || argc == 3);
	int eir = argc == 3 && !strcmp(argv[2], "eir");
	int cod = argc == 3 && !strcmp(argv[2], "class");
	size_t len = cod ? 7 : eir ? 245 : 252;
	char op[40], bytes[40];

	if (cod) {
		filter.opcode = 0x0c24;
		cmd[1] = 0x24;
		cmd[3] = 3;
		memset(cmd + 4, 0, 3);
	}
	if (eir) {
		filter.opcode = 0x0c52;
		cmd[1] = 0x52;
		cmd[3] = 241;
		memset(cmd + 4, 0, 241);
	}
	fault = atoi(argv[1]);
	assert(fault <= 14);
	snprintf(op, sizeof(op), "type=0 op=%04x ", filter.opcode);
	snprintf(bytes, sizeof(bytes), "bytes=%zu/%zu ", fault == 1 ?
		 (len + 6) / 16 * 16 : len + 6, len + 6);
	int ok = !fault || fault == 7 || fault == 8 || fault == 10;
	const char *error = fault == 11 || fault == 12 ? "err=-74" : "err=-110";
	f = fopen(P "name_fault", "r+");
	assert(f && fprintf(f, "%u\n", fault) > 0 && !fclose(f));
	s = socket(31, SOCK_RAW, 1);
	assert(s >= 0 && !bind(s, (const struct sockaddr *)&addr, sizeof(addr)));
	assert(!setsockopt(s, 0, 2, &filter, sizeof(filter)));
	assert(write(s, cmd, len) == (ssize_t)len);
	if (ok || fault == 9) {
		struct pollfd fd = { .fd = s, .events = POLLIN };

		assert(poll(&fd, 1, 2000) == 1);
		assert(read(s, event, sizeof(event)) == 7);
		assert(event[0] == 4 && event[1] == 14 && event[4] == cmd[1] &&
		       event[5] == 0x0c && !event[6]);
		assert(poll(&fd, 1, 250) == 0);
	}
	for (int i = 0; i < 500; ++i) {
		/* Ошибка HCI фиксируется до shared-stop. Читаем флаг остановки
		 * первым, чтобы не принять предыдущий ack-wait за итог операции. */
		read_value(P "gps413_diag", gps);
		read_value(P "bt413_diag", text);
		if (strstr(text, op) &&
		    ((ok && strstr(text, "hci-complete ")) ||
		     (fault == 4 && strstr(text, "acked ")) ||
		     (fault && fault != 4 && strstr(gps, "shared-stop ") &&
		      strstr(text, error))))
			break;
		usleep(10000);
	}
	printf("GPS413_NAME fault=%u %s", fault, text);
	fflush(stdout);
	assert(strstr(text, op));
	if (fault == 4)
		usleep(300000);
	char summary[160];
	read_value(cod ? P "bt419_class" : eir ? P "bt417_eir" : P "bt415_name", summary);
	printf("GPS415_RESULT %u %s", fault, summary);
	assert(strstr(summary, fault == 2 || fault == 5 || fault == 13 ? "retries=3 " :
			       fault == 7 || fault == 8 ? "retries=1 " : "retries=0 "));
	assert(strstr(summary, fault == 5 ? "other_ack=4 " :
			       fault == 8 || fault == 9 || fault == 14 ? "other_ack=1 " : "other_ack=0 "));
	assert(strstr(summary, ok || fault == 9 ? "complete=1" : "complete=0"));
	assert(strstr(summary, ok || fault == 4 ? " ack=1 " : " ack=0 "));
	read_value(P "bt418_rx", summary);
	printf("GPS418_RX %u %s", fault, summary);
	assert(!strcmp(summary, fault == 10 ? "sync=1 header=0 crc=0\n" :
				fault == 11 ? "sync=0 header=1 crc=0\n" :
				fault == 12 ? "sync=0 header=0 crc=1\n" :
				fault == 13 ? "sync=4 header=0 crc=0\n" :
					      "sync=0 header=0 crc=0\n"));
	close(s);
	if (ok || fault == 4) {
		assert(strstr(text, bytes) && strstr(text, "ack=1 err=0"));
		assert(!strncmp(text, ok ? "hci-complete " : "acked ", ok ? 13 : 6));
		read_value(P "bt411_state", text);
		assert(!strncmp(text, "registered", 10));
	} else {
		const char *stage = fault == 1 ? "tx " : fault == 3 ? "rx-header " :
				    fault == 6 ? "rx-body " : fault == 11 ? "bad-header " :
				    fault == 12 ? "bad-crc " : "ack-timeout ";

		assert(!strncmp(text, stage, strlen(stage)));
		assert(strstr(text, bytes));
		assert(strstr(text, "ack=0 ") && strstr(text, error));
		assert(strstr(gps, "shared-stop ") && strstr(gps, error));
		assert(open("/dev/stpgps", O_RDONLY) < 0 && errno == EIO);
		assert(open("/dev/stpgps2", O_RDONLY) < 0 && errno == EIO);
	}
	return 0;
}
