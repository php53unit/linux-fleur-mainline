// SPDX-License-Identifier: GPL-3.0-only
// Весь обмен выполняется в главном контексте службы Waydroid.
#include "Sensors.h"
#include <algorithm>
#include <cassert>
#include <cerrno>
#include <climits>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <fcntl.h>
#include <unistd.h>

namespace waydroid::sensors::implementation {
static constexpr int types[]{SENSOR_TYPE_ACCELEROMETER, SENSOR_TYPE_GYROSCOPE};
static constexpr double divisor[]{1000., 7505747.};
static constexpr int64_t minNs = 20000000, maxNs = 500000000;

static bool readField(int dir, const char *name, char (&buf)[64]) {
    int fd = openat(dir, name, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0)
        return false;
    ssize_t n = read(fd, buf, sizeof(buf));
    close(fd);
    if (n < 2 || n >= (ssize_t)sizeof(buf) || buf[n - 1] != '\n')
        return false;
    buf[n - 1] = 0;
    return true;
}

bool Sensors::readAxes(int i, sensors_event_t &e) {
    float xyz[3];
    for (int k = 0; k < 3; ++k) {
        char field[40], buf[64], *end;
        snprintf(field, sizeof(field), "in_%s_%c_raw", i ? "anglvel" : "accel", 'x' + k);
        if (!readField(dir, field, buf))
            return false;
        long value = strtol(buf, &end, 10);
        if (*end || end == buf || value > INT_MAX || value < INT_MIN)
            return false;
        xyz[k] = value / divisor[i];
    }
    timespec ts;
    if (clock_gettime(CLOCK_BOOTTIME, &ts))
        return false;
    e.timestamp = ts.tv_sec * 1000000000LL + ts.tv_nsec;
    e.sensorHandle = i + 1;
    e.sensorType = types[i];
    // Статус калибровки из SCP не экспортируется через IIO.
    e.u.vec3 = {xyz[0], xyz[1], xyz[2], UNRELIABLE};
    return true;
}

Sensors::Sensors() {
#ifdef FLEUR_IMU_TEST
    const char *device = "model-dual";
#else
    const char *device = "fleur-nanohub";
#endif
    for (int n = 0; n < 256; ++n) {
        char path[96], name[64];
        snprintf(path, sizeof(path), "/sys/bus/iio/devices/iio:device%d", n);
        dir = open(path, O_RDONLY | O_CLOEXEC | O_DIRECTORY);
        if (dir < 0)
            continue;
        sensors_event_t probe{};
        if (readField(dir, "name", name) && !strcmp(name, device) &&
            readAxes(0, probe) && readAxes(1, probe))
            return;
        close(dir);
        dir = -1;
    }
    // Не регистрируем пустой HAL, если контроллер ещё не готов.
    std::exit(ENODEV);
}

Sensors::~Sensors() { close(dir); }

std::vector<sensor_t> Sensors::getSensorsList() {
    auto label = [](GBinderHidlString &s, const char *value) {
        s.data.str = value;
        s.len = strlen(value);
    };
    std::vector<sensor_t> result(2);
    for (int i = 0; i < 2; ++i) {
        sensor_t &s = result[i];
        s.handle = i + 1;
        label(s.name, i ? "NanoHub Gyroscope" : "NanoHub Accelerometer");
        label(s.vendor, "MediaTek");
        s.version = 1;
        s.type = types[i];
        label(s.typeAsString, i ? "android.sensor.gyroscope" : "android.sensor.accelerometer");
        label(s.requiredPermission, "");
        s.minDelay = minNs / 1000;
        s.maxDelay = maxNs / 1000;
        s.maxRange = i ? 34.91f : 156.91f;
        s.resolution = 1. / divisor[i];
        s.flags = SENSOR_FLAG_CONTINUOUS_MODE;
    }
    return result;
}

int Sensors::activate(int32_t h, bool on) {
    if (h != 1 && h != 2)
        return RESULT_BAD_VALUE;
    enabled[h - 1] = on;
    due[h - 1] = 0;
    if (!on)
        fifo.erase(std::remove_if(fifo.begin(), fifo.end(), [h](const auto &e) {
            return e.sensorHandle == h && e.sensorType != SENSOR_TYPE_META_DATA;
        }), fifo.end());
    return RESULT_OK;
}

int Sensors::batch(int32_t h, int64_t ns) {
    if ((h != 1 && h != 2) || ns <= 0)
        return RESULT_BAD_VALUE;
    periods[h - 1] = std::clamp(ns, minNs, maxNs);
    due[h - 1] = 0;
    return RESULT_OK;
}

int Sensors::flush(int32_t h) {
    if ((h != 1 && h != 2) || !enabled[h - 1])
        return RESULT_BAD_VALUE;
    if (fifo.size() >= 32)
        return RESULT_NO_MEMORY;
    sensors_event_t e{};
    e.sensorHandle = h;
    e.sensorType = SENSOR_TYPE_META_DATA;
    e.u.meta.what = META_DATA_FLUSH_COMPLETE;
    fifo.push_back(e);
    return RESULT_OK;
}

void Sensors::sample() {
    timespec ts;
    if (clock_gettime(CLOCK_BOOTTIME, &ts))
        return;
    int64_t now = ts.tv_sec * 1000000000LL + ts.tv_nsec;
    for (int i = 0; i < 2; ++i) {
        if (!enabled[i] || due[i] > now)
            continue;
        sensors_event_t e{};
        if (readAxes(i, e))
            fifo.push_back(e);
        due[i] = now + periods[i];
    }
}

std::vector<sensors_event_t> Sensors::poll(int32_t count, int *err) {
    *err = count > 0 ? RESULT_OK : RESULT_BAD_VALUE;
    if (count <= 0)
        return {};
    while (fifo.empty() && !killed) {
        sample();
        if (fifo.empty()) {
#ifdef FLEUR_IMU_TEST
            break;
#else
            // При блокирующем poll продолжаем принимать activate и flush.
            guint timer = 0;
            if (enabled[0] || enabled[1])
                timer = g_timeout_add(20, [](void *) -> gboolean {
                    return G_SOURCE_CONTINUE;
                }, nullptr);
            g_main_context_iteration(nullptr, TRUE);
            if (timer)
                g_source_remove(timer);
#endif
        }
    }
    std::vector<sensors_event_t> out;
    while (!fifo.empty() && (int)out.size() < count) {
        out.push_back(fifo.front());
        fifo.pop_front();
    }
    return out;
}
} // namespace waydroid::sensors::implementation

#ifdef FLEUR_IMU_TEST
int main() {
    waydroid::sensors::implementation::Sensors s;
    auto list = s.getSensorsList();
    assert(list.size() == 2 && list[0].type == 1 && list[1].type == 4);
    assert(s.batch(1, 0) == RESULT_BAD_VALUE && s.flush(2) == RESULT_BAD_VALUE);
    assert(s.activate(3, true) == RESULT_BAD_VALUE);
    assert(!s.batch(2, 1000000) && !s.activate(1, true) && !s.activate(2, true));
    int err;
    auto events = s.poll(2, &err);
    assert(!err && events.size() == 2 && events[0].timestamp > 0);
    auto a = events[0].u.vec3;
    auto g = events[1].u.vec3;
    assert(a.x == -0.125f && a.y == 0.25f && a.z == 9.807f);
    assert(g.x == -1.f && g.y == float(200012. / 7505747.) && g.z == float(123. / 7505747.));
    assert(!s.flush(1) && !s.activate(1, false));
    events = s.poll(1, &err);
    assert(events.size() == 1 && events[0].u.meta.what == META_DATA_FLUSH_COMPLETE);
    usleep(550000);
    assert(s.poll(2, &err).empty());
    puts("TINY449_WAYDROID_ABI_OK");
}
#endif
