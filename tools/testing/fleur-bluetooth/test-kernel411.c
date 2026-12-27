// SPDX-License-Identifier: GPL-2.0-only
#include <sys/socket.h>
#include <stdio.h>
#include <unistd.h>
#ifndef AF_BLUETOOTH
#define AF_BLUETOOTH 31
#endif
int main(void)
{
	int hci = socket(AF_BLUETOOTH, SOCK_RAW, 1);
	int l2cap = socket(AF_BLUETOOTH, SOCK_SEQPACKET, 0);

	if (hci < 0 || l2cap < 0) {
		perror("Bluetooth socket");
		return 1;
	}
	close(hci);
	close(l2cap);
	puts("MIEL_BT_KERNEL_OK");
	return 0;
}
