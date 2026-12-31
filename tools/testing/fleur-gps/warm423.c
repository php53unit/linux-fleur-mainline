// SPDX-License-Identifier: GPL-2.0-only
/* Только mnld на Waydroid. Наличие NVRAM и результат запроса определяет Xiaomi. */
#include <elf.h>
#include <stdint.h>
#include <string.h>
#include <sys/auxv.h>
#include <time.h>

static unsigned int delay_us(unsigned int requested, uintptr_t caller,
                             const Elf64_Phdr *ph, unsigned long count,
                             const char *device, int have_nvram)
{
    static const unsigned char id[] = {
        0x9c, 0x6b, 0xb8, 0x91, 0xc2, 0x42, 0xb8, 0x8e,
        0xd0, 0x90, 0x75, 0xd7, 0x23, 0xdd, 0xc4, 0xdb
    };
    uintptr_t base;

    if (requested != 500000 || have_nvram || strcmp(device, "waydroid_arm64") ||
        !ph || count != 13 || ph[0].p_type != PT_PHDR || ph[0].p_vaddr != 64)
        return requested;
    base = (uintptr_t)ph - 64;
    /* Сверяем адрес возврата из usleep, сегмент и GNU build-id именно
     * этого mnld. В соседнем цикле ожидания gps_emi те же 500 мс. */
    if (caller != base + 0x56128 || ph[10].p_type != PT_LOAD ||
        !(ph[10].p_flags & PF_R) || ph[10].p_vaddr != 0x120000 ||
        ph[10].p_filesz < 0x50 || ph[10].p_memsz < 0x50 ||
        ph[12].p_type != PT_NOTE || ph[12].p_vaddr != 0x120030 ||
        ph[12].p_filesz != 32 ||
        memcmp((const void *)(base + 0x120040), id, sizeof(id)))
        return requested;
    return 10000; /* 20 штатных проверок за 200 мс вместо 10 с. */
}

#ifndef TEST_WARM423
extern int __system_property_get(const char *, char *);
extern const void *__system_property_find(const char *);

int usleep(unsigned int us)
{
    if (us == 500000) {
        char device[92] = {0};
        __system_property_get("ro.product.device", device);
        us = delay_us(us, (uintptr_t)__builtin_return_address(0),
                      (const Elf64_Phdr *)getauxval(AT_PHDR), getauxval(AT_PHNUM),
                      device, __system_property_find("vendor.service.nvram_init") != NULL);
    }
    /* Как usleep в bionic, включая EINTR. */
    struct timespec ts = { us / 1000000, (us % 1000000) * 1000 };
    return nanosleep(&ts, NULL);
}
#else
#include <assert.h>
#include <stdio.h>

int main(int argc, char **argv)
{
    /* Проверяем реальные заголовки ELF и note из локальной копии Xiaomi. */
    static unsigned char image[0x120050] __attribute__((aligned(8)));
    Elf64_Phdr *ph = (void *)(image + 64);
    uintptr_t caller = (uintptr_t)image + 0x56128;
    const char *device = "waydroid_arm64";
    assert(argc == 2);
    FILE *file = fopen(argv[1], "rb");
    assert(file && fread(image, 1, 64 + 13 * sizeof(*ph), file) == 64 + 13 * sizeof(*ph));
    assert(fseek(file, 0x70030, SEEK_SET) == 0);
    assert(fread(image + 0x120030, 1, 32, file) == 32);
    fclose(file);
    assert(delay_us(500000, caller, ph, 13, device, 0) == 10000);
    assert(delay_us(500000, caller, ph, 13, device, 1) == 500000);
    assert(delay_us(500000, caller, ph, 13, "other", 0) == 500000);
    assert(delay_us(500000, caller + 4, ph, 13, device, 0) == 500000);
    assert(delay_us(200000, caller, ph, 13, device, 0) == 200000);
    assert(delay_us(500000, caller, ph, 12, device, 0) == 500000);
    image[0x120040] ^= 1;
    assert(delay_us(500000, caller, ph, 13, device, 0) == 500000);
    puts("mnld wait OK");
    return 0;
}
#endif
