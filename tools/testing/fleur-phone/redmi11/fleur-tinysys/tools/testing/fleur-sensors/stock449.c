// SPDX-License-Identifier: GPL-2.0-only
#define main accel_main
#include "stock413.c"
#undef main

_Static_assert(ID_GYROSCOPE == 3 && SENSOR_TYPE_GYROSCOPE == 4, "gyro");
FIELD(data_unit_t, gyroscope_t.x, 12);
FIELD(data_unit_t, gyroscope_t.y, 16);
FIELD(data_unit_t, gyroscope_t.z, 20);
_Static_assert(ID_MAGNETIC == 1 && SENSOR_TYPE_MAGNETIC_FIELD == 2, "mag");
_Static_assert(ID_LIGHT == 4 && SENSOR_TYPE_LIGHT == 5, "light");
FIELD(data_unit_t, magnetic_t.x, 12);
FIELD(data_unit_t, magnetic_t.y, 16);
FIELD(data_unit_t, magnetic_t.z, 20);
FIELD(data_unit_t, light, 12);
_Static_assert((int)CUST_ACTION_GET_RAW_DATA == N_LIGHT_RAW, "ALS raw");
FIELD(SCP_SENSOR_HUB_SET_CUST_RSP, getRawData.uint8_data, 8);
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
	memset(p, 0, sizeof(p));
	cmd.sensorType = SENSOR_TYPE_MAGNETIC_FIELD;
	cmd.rate = 25 * 1024;
	memcpy(p, &cmd, sizeof(cmd));
	emit("mag_command", p);
	d = (struct data_unit_t){ .sensor_type = ID_MAGNETIC, .time_stamp = 80 };
	d.magnetic_t.x = -3125;
	d.magnetic_t.y = 2048;
	d.magnetic_t.z = -7;
	memcpy(p, &d, sizeof(d));
	emit("mag_record", p);
	memset(p, 0, sizeof(p));
	cmd.sensorType = SENSOR_TYPE_LIGHT;
	cmd.rate = 5 * 1024;
	memcpy(p, &cmd, sizeof(cmd));
	emit("light_command", p);
	d = (struct data_unit_t){ .sensor_type = ID_LIGHT, .time_stamp = 20 };
	d.light = 321;
	memcpy(p, &d, sizeof(d));
	emit("light_record", p);
	union SCP_SENSOR_HUB_DATA light = {0};
	light.get_data_req.sensorType = ID_LIGHT;
	light.get_data_req.action = SENSOR_HUB_GET_DATA;
	emit("light_request", &light);
	memcpy(light.get_data_rsp.data.int8_Data, &d, sizeof(d));
	emit("light_response", &light);
	memset(&light, 0, sizeof(light));
	light.set_cust_req.sensorType = ID_LIGHT;
	light.set_cust_req.action = SENSOR_HUB_SET_CUST;
	light.set_cust_req.getRawData.action = CUST_ACTION_GET_RAW_DATA;
	emit("light_raw_request", &light);
	light.set_cust_rsp.getRawData.uint32_data[0] = 0x123456ab;
	emit("light_raw_response", &light);
	union SCP_SENSOR_HUB_DATA event = {0};
	event.notify_rsp.action = SENSOR_HUB_NOTIFY;
	event.notify_rsp.event = SCP_DIRECT_PUSH;
	event.notify_rsp.currWp = 3 * sizeof(struct data_unit_t);
	emit("push_event", &event);
	return 0;
}
