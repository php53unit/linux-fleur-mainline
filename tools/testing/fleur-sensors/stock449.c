// SPDX-License-Identifier: GPL-2.0-only
#define main accel_main
#include "stock413.c"
#undef main

_Static_assert(ID_GYROSCOPE == 3 && SENSOR_TYPE_GYROSCOPE == 4, "gyro");
FIELD(data_unit_t, gyroscope_t.x, 12);
FIELD(data_unit_t, gyroscope_t.y, 16);
FIELD(data_unit_t, gyroscope_t.z, 20);
FIELD(SCP_SENSOR_HUB_NOTIFY_RSP, currWp, 8);
_Static_assert(SCP_DIRECT_PUSH == 4 && SCP_FIFO_FULL == 1, "notify");

int main(void)
{
	struct ConfigCmd cmd = {
		.evtType = EVT_NO_SENSOR_CONFIG_EVENT, .rate = 50 * 1024,
		.sensorType = SENSOR_TYPE_GYROSCOPE, .cmd = CONFIG_CMD_ENABLE,
	};
	struct data_unit_t d = { .sensor_type = ID_GYROSCOPE, .time_stamp = 100 };
	u8 p[48] = {};

	if (accel_main())
		return 1;
	memcpy(p, &cmd, sizeof(cmd));
	emit("gyro_command", p);
	d.gyroscope_t.x = -7505747;
	d.gyroscope_t.y = 200012;
	d.gyroscope_t.z = 123;
	memcpy(p, &d, sizeof(d));
	emit("gyro_record", p);
	union SCP_SENSOR_HUB_DATA event = {0};
	event.notify_rsp.action = SENSOR_HUB_NOTIFY;
	event.notify_rsp.event = SCP_DIRECT_PUSH;
	event.notify_rsp.currWp = 44;
	emit("push_event", &event);
	return 0;
}
