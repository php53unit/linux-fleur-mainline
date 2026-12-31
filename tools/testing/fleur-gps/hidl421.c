// SPDX-License-Identifier: GPL-2.0-only
/* Android 13, arm64. Используем только штатный HIDL Xiaomi.
 * В этом контейнере общий процесс AIDL + HIDL завершается при регистрации. */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <unistd.h>

struct instance { uint64_t words[3]; };
_Static_assert(sizeof(void *) == 8 && sizeof(struct instance) == 24, "arm64 VNDK");
#ifndef TEST421
extern void configure(size_t, bool) __asm__("_ZN7android8hardware22configureRpcThreadpoolEmb");
extern void join(void) __asm__("_ZN7android8hardware17joinRpcThreadpoolEv");
extern void *HIDL_FETCH_IGnss(const char *name);
/* Строкой управляет libc++ VNDK. Не кодируем short string вручную. */
#define STRING "_ZNSt3__112basic_stringIcNS_11char_traitsIcEENS_9allocatorIcEEE"
extern void make_name(struct instance *, const char *, size_t) __asm__(STRING "6__initEPKcm");
extern void free_name(struct instance *) __asm__(STRING "D1Ev");
extern int publish(void *, const struct instance *) __asm__(
    "_ZN7android8hardware4gnss4V2_15IGnss17registerAsServiceERKNSt3__112basic_stringIcNS4_11char_traitsIcEENS4_9allocatorIcEEEE");
#else
#include <assert.h>
#include <string.h>
static int fault, phase;
static void configure(size_t n, bool joins) { assert(n == 2 && joins && !phase); phase++; }
static void *HIDL_FETCH_IGnss(const char *name)
{
    assert(phase == 1 && !strcmp(name, "default"));
    phase++;
    return fault == 1 ? NULL : &fault;
}
static void make_name(struct instance *s, const char *p, size_t n)
{
    assert(phase == 2 && !strcmp(p, "default") && n == 7);
    s->words[0] = 1;
    phase++;
}
static int publish(void *service, const struct instance *s)
{
    assert(phase == 3 && service == &fault && s->words[0]);
    phase++;
    return fault == 2 ? -1 : 0;
}
static void free_name(struct instance *s) { assert(phase == 4 && s->words[0]); phase++; }
static void join(void) { assert(phase == 5 && !fault); phase++; }
#endif

static int serve(void)
{
    static const char name[] = "default";
    struct instance instance = {0};

    configure(2, true);
    void *service = HIDL_FETCH_IGnss(name);
    if (!service)
        return 1;
    make_name(&instance, name, sizeof(name) - 1);
    int err = publish(service, &instance);
    free_name(&instance);
    if (err)
        return 2;
    join();
    return 3;
}
#ifdef TEST421
int main(void)
{
    for (fault = 0; fault <= 2; fault++) {
        phase = 0;
        assert(serve() == (fault ? fault : 3));
        assert(phase == (fault == 1 ? 2 : fault == 2 ? 5 : 6));
    }
    return 0;
}
#else
void fleur421_start(void) { _exit(serve()); }
#endif
