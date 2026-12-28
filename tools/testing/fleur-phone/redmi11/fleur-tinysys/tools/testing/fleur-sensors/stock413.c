// SPDX-License-Identifier: GPL-2.0-only
/* Независимые эталонные кадры из структур Xiaomi, без связи с SCP. */
#include <assert.h>
#include <stddef.h>
#include <sys/types.h>
#include <stdio.h>
#include "nano413.h"
#define CONFIG_NANOHUB 1
#define __packed __attribute__((packed))
#include <SCP_sensorHub.h>
#include <hwmsensor.h>
#define FIELD(s, f, off) _Static_assert(offsetof(struct s, f) == off, #f)
_Static_assert(ID_ACCELEROMETER == 0 && SENSOR_TYPE_ACCELEROMETER == 1, "handle");
_Static_assert(SENSOR_HUB_GET_DATA == N_DATA && SENSOR_HUB_SET_CUST == N_CUST, "command");
_Static_assert((int)CUST_ACTION_GET_SENSOR_INFO == N_INFO, "subcommand");
_Static_assert(sizeof(union SCP_SENSOR_HUB_DATA) == N_FRAME, "IPI");
_Static_assert(sizeof(struct data_unit_t) == 44, "payload");
FIELD(SCP_SENSOR_HUB_SET_CUST_REQ, getInfo.action, 4);
FIELD(SCP_SENSOR_HUB_SET_CUST_RSP, getInfo.sensorInfo.name, 8);
FIELD(SCP_SENSOR_HUB_GET_DATA_RSP, data, 4);
FIELD(data_unit_t, time_stamp, 4);
FIELD(data_unit_t, accelerometer_t.x, 12);
FIELD(data_unit_t, accelerometer_t.y, 16);
FIELD(data_unit_t, accelerometer_t.z, 20);

FIELD(SCP_SENSOR_HUB_NOTIFY_RSP, event, 2);
FIELD(SCP_SENSOR_HUB_SET_CONFIG_REQ, bufferBase, 4);
FIELD(sensorFIFO, data, 16);
FIELD(ConfigCmd, rate, 12);
FIELD(ConfigCmd, sensorType, 16);
_Static_assert(sizeof(struct ConfigCmd) == 20, "config");

static void emit(const char *name, const void *data)
{
	const unsigned char *p = data;

	printf("static const unsigned char %s[48] = {", name);
	for (int i = 0; i < 48; i++)
		printf("%s%u,", i % 12 ? " " : "\n\t", p[i]);
	puts("\n};");
}

int main(void)
{
	union SCP_SENSOR_HUB_DATA m = {0};
	struct data_unit_t d = {0};
	struct nano_sample s = {0};
	char name[N_NAME];
	u8 packet[N_FRAME + 2], *p = packet + 1;

	struct ConfigCmd cmd = {
		.evtType = EVT_NO_SENSOR_CONFIG_EVENT,
		.rate = 50 * 1024, .sensorType = SENSOR_TYPE_ACCELEROMETER,
		.cmd = CONFIG_CMD_ENABLE,
	};

	m.notify_rsp.action = SENSOR_HUB_NOTIFY;
	m.notify_rsp.event = SCP_INIT_DONE;
	emit("init_event", &m);
	memset(&m, 0, sizeof(m));
	m.set_config_req.action = SENSOR_HUB_SET_CONFIG;
	m.set_config_req.bufferBase = 0x60038200;
	emit("config_request", &m);
	memset(packet, 0, sizeof(packet));
	memcpy(packet, &cmd, sizeof(cmd));
	emit("config_command", packet);
	memset(&m, 0, sizeof(m));
	m.set_cust_req.sensorType = ID_ACCELEROMETER;
	m.set_cust_req.action = SENSOR_HUB_SET_CUST;
	m.set_cust_req.getInfo.action = CUST_ACTION_GET_SENSOR_INFO;
	nano_request(p, true);
	assert(!memcmp(p, &m, sizeof(m)));
	emit("info_request", &m);
	memcpy(m.set_cust_rsp.getInfo.sensorInfo.name, "model-imu", 10);
	memcpy(p, &m, sizeof(m));
	emit("info_response", p);
	assert(!nano_name(p, 48, name) && !strcmp(name, "model-imu"));
	p[5]++;
	assert(nano_name(p, 48, name) == -EPROTO);
	p[5] = 0;
	memset(p + 8, 'x', 16);
	assert(nano_name(p, 48, name) == -EBADMSG);
	p[8] = '\n';
	assert(nano_name(p, 48, name) == -EBADMSG);
	memset(&m, 0, sizeof(m));
	m.get_data_req.sensorType = ID_ACCELEROMETER;
	m.get_data_req.action = SENSOR_HUB_GET_DATA;
	nano_request(p, false);
	assert(!memcmp(p, &m, sizeof(m)));
	emit("data_request", &m);
	d.time_stamp = UINT64_C(0x100000018);
	d.accelerometer_t.x = -125;
	d.accelerometer_t.y = 250;
	d.accelerometer_t.z = 9807;
	memcpy(p, &m, sizeof(m));
	memcpy(p + offsetof(struct SCP_SENSOR_HUB_GET_DATA_RSP, data), &d, sizeof(d));
	emit("data_response", p);
	for (int i = 0; i <= 49; i++)
		if (i != 48)
			assert(nano_decode(p, i, &s) == -EMSGSIZE);
	for (int i = 0; i <= 5; i++) {
		if (i == 3)
			continue;
		p[i] ^= 1;
		assert(nano_decode(p, 48, &s) == (i == 2 ? -EREMOTEIO : -EPROTO));
		assert(!s.timestamp);
		p[i] ^= 1;
	}
	assert(!nano_decode(p, 48, &s));
	assert(s.timestamp == d.time_stamp && s.axis[0] == -125 &&
	       s.axis[1] == 250 && s.axis[2] == 9807);
	assert(nano_decode(p, 48, &s) == -ESTALE);
	memset(p + 8, 0, 8);
	assert(nano_decode(p, 48, &s) == -ESTALE);
	assert(s.timestamp == d.time_stamp);
	return 0;
}
