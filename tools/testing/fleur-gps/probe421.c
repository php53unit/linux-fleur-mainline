// SPDX-License-Identifier: GPL-2.0-only
/* Проверка интерфейса Xiaomi в отдельном процессе Waydroid. Содержимое
 * сообщений и положение приёмника никогда не выводятся. */
#include <hardware/gps.h>
#include <stdatomic.h>
#include <stdlib.h>
#include <unistd.h>

extern hw_module_t HAL_MODULE_INFO_SYM;
extern int __android_log_print(int, const char *, const char *, ...);
#define REPORT(fmt, ...) __android_log_print(4, "Fleur421", fmt, ##__VA_ARGS__)

_Static_assert(sizeof(GpsCallbacks) == 96 && sizeof(struct gps_device_t) == 128,
               "Android 13 arm64 GPS ABI");
static atomic_uint fixes, frames, statuses, reports;

static void location(GpsLocation *loc)
{
    if (loc && loc->size >= sizeof(*loc) && (loc->flags & GPS_LOCATION_HAS_LAT_LONG))
        ++fixes;
}

static void status(GpsStatus *s) { if (s) ++statuses; }
static void sv(GpsSvStatus *s) { if (s) ++reports; }
static void satellites(GnssSvStatus *s) { if (s) ++reports; }
static void sentence(GpsUtcTime t, const char *buf, int n)
{
    if (buf && n > 0)
        ++frames;
}
static void ignore(void) {}
static void capabilities(uint32_t mask) {}
static void system_info(const GnssSystemInfo *info) {}

struct work {
    void (*run)(void *);
    void *arg;
};

static void *worker(void *arg)
{
    struct work work = *(struct work *)arg;
    free(arg);
    work.run(work.arg);
    return NULL;
}

static pthread_t spawn(const char *name, void (*run)(void *), void *arg)
{
    pthread_t thread;
    struct work *item = malloc(sizeof(*item));
    if (!item)
        return 0;
    *item = (struct work){run, arg};
    if (pthread_create(&thread, NULL, worker, item)) {
        free(item);
        return 0;
    }
    return thread;
}

/* MTK V2.1::Gnss::sGnssCb содержит ещё два поля после заголовка
 * Android. Внешний запрос координат не обслуживаем. */
struct mtk_callbacks {
    GpsCallbacks base;
    void (*name)(const char *, int);
    void (*request)(bool, bool);
};
_Static_assert(sizeof(struct mtk_callbacks) == 112, "MTK callbacks");
static void name(const char *text, int n) {}
static void request(bool independent, bool emergency) {}

static struct mtk_callbacks callbacks = {
    .base = {
    .size = sizeof(struct mtk_callbacks), .location_cb = location,
    .status_cb = status, .sv_status_cb = sv, .nmea_cb = sentence,
    .set_capabilities_cb = capabilities, .acquire_wakelock_cb = ignore,
    .release_wakelock_cb = ignore, .request_utc_time_cb = ignore,
    .create_thread_cb = spawn, .set_system_info_cb = system_info,
    .gnss_sv_status_cb = satellites,
    },
    .name = name, .request = request,
};

static int check_gps(hw_module_t *module)
{
    struct hw_device_t *dev = NULL;
    if (!module || !module->methods || !module->methods->open)
        return 2;
    int err = module->methods->open(module, GPS_HARDWARE_MODULE_ID, &dev);
    REPORT("open=%d", err);
    if (err || !dev)
        return 3;
    struct gps_device_t *gps = (struct gps_device_t *)dev;
    const GpsInterface *api = gps->get_gps_interface ? gps->get_gps_interface(gps) : NULL;
    if (!api || api->size < sizeof(*api) || !api->init || !api->start ||
        !api->set_position_mode || !api->stop || !api->cleanup)
        return 4;
    err = api->init(&callbacks.base);
    REPORT("init=%d", err);
    if (err)
        return 5;
    err = api->set_position_mode(GPS_POSITION_MODE_STANDALONE,
                                 GPS_POSITION_RECURRENCE_PERIODIC, 1000, 0, 0);
    REPORT("mode=%d", err);
    if (!err) {
        err = api->start();
        REPORT("start=%d", err);
        if (!err) {
            for (int i = 0; i < 12 && !fixes; i++) {
                sleep(5);
                REPORT("tick=%d status=%u sv=%u nmea=%u fixes=%u", i,
                       statuses, reports, frames, fixes);
            }
            err = api->stop();
            REPORT("stop=%d", err);
        }
    }
    api->cleanup();
    if (dev->close)
        dev->close(dev);
    return err ? 6 : (fixes ? 0 : 7);
}

#ifndef TEST421
void fleur421_start(void)
{
    int result = check_gps(&HAL_MODULE_INFO_SYM);
    REPORT("end=%d", result);
    _exit(result);
}
#else
#include <assert.h>
int __android_log_print(int level, const char *tag, const char *msg, ...) { return 0; }
static int phase;
static int mode(GpsPositionMode m, GpsPositionRecurrence r, uint32_t i, uint32_t a, uint32_t t)
{
    assert(!m && !r && i == 1000 && phase == 1);
    phase++;
    return 0;
}
static int init(GpsCallbacks *cb) { assert(cb == &callbacks.base && cb->size == 112); phase++; return 0; }
static int start(void) { assert(phase == 2); phase++; return 0; }
static int stop(void) { assert(phase == 3); phase++; return 0; }
static void cleanup(void) { assert(phase == 4); phase++; }
static const GpsInterface *get(struct gps_device_t *dev)
{
    static GpsInterface ops = {.size=sizeof(ops), .init=init, .set_position_mode=mode,
                                .start=start, .stop=stop, .cleanup=cleanup};
    return &ops;
}
static int model_open(const hw_module_t *m, const char *name, hw_device_t **out)
{
    static struct gps_device_t d = {.get_gps_interface=get};
    *out = &d.common;
    return 0;
}
int main(void)
{
    hw_module_methods_t methods = {.open=model_open};
    hw_module_t module = {.methods=&methods};
    assert(check_gps(NULL) == 2);
    fixes = 1;
    assert(!check_gps(&module) && phase == 5);
    return 0;
}
#endif
