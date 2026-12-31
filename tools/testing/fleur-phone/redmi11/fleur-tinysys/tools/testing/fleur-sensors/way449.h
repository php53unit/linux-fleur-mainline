// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <gbinder.h>
#include <gutil_log.h>
#include <glib-unix.h>
#include <deque>
#include <vector>
#include "hybrisbindertypes.h"

namespace waydroid::sensors::implementation {
class Sensors {
    int dir = -1;
    bool killed = false;
    bool enabled[2]{};
    int64_t periods[2]{20000000, 20000000}, due[2]{};
    std::deque<sensors_event_t> fifo;
    bool readAxes(int i, sensors_event_t &e);
    void sample();

public:
    Sensors();
    ~Sensors();
    std::vector<sensor_t> getSensorsList();
    int activate(int32_t handle, bool on);
    int batch(int32_t handle, int64_t periodNs);
    int flush(int32_t handle);
    std::vector<sensors_event_t> poll(int32_t maxCount, int *err);
    void killLoops() { killed = true; }
};
}
