// SPDX-License-Identifier: GPL-2.0-only
// Только для GNSS Xiaomi на VNDK 33. Не передаём аргументы ошибки в журнал.
extern void abort(void) __attribute__((noreturn));
void verbose_abort(const char *, ...) __asm__("_ZNSt3__122__libcpp_verbose_abortEPKcz")
    __attribute__((noreturn));

void verbose_abort(const char *format, ...)
{
    (void)format;
    abort();
}

#ifdef TEST_COMPAT420
#include <signal.h>
#include <sys/wait.h>
#include <unistd.h>
int main(void)
{
    int status;
    pid_t pid = fork();
    if (pid == 0)
        verbose_abort("test %d", 420);
    return pid < 0 || waitpid(pid, &status, 0) != pid ||
           !WIFSIGNALED(status) || WTERMSIG(status) != SIGABRT;
}
#endif
