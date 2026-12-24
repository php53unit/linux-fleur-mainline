#!/bin/sh
# Только чтение. Второй аргумент не нужен, корень можно заменить для тестов.
set -u
root=${1:-}
fail=0
check_summary() {
    file=$1
    pattern=$2
    label=$3
    if [ ! -r "$root$file" ]; then
        echo "$label: сводка недоступна"
        fail=1
    elif grep -iEq "$pattern" "$root$file"; then
        echo "$label: имя найдено, владение не подтверждено"
    else
        echo "$label: имя не найдено"
        fail=1
    fi
}
check_summary /sys/kernel/debug/regulator/regulator_summary 'vmodem|vmd1|vsram.md' 'Питание MD1'
check_summary /sys/kernel/debug/clk/clk_summary 'scp-sys-md1|md1-main|clkbuf.*cel' 'Часы MD1'
if [ -d "$root/sys/class/wwan" ]; then
    echo 'Класс WWAN доступен'
else
    echo 'Класс WWAN отсутствует'
fi
found=0
for entry in "$root"/sys/class/net/ccmni* "$root"/sys/class/net/rmnet* "$root"/sys/class/net/wwan*; do
    if [ -e "$entry" ]; then
        echo "Интерфейс: ${entry##*/}"
        found=1
    fi
done
if [ "$found" -eq 0 ]; then
    echo 'Модемный сетевой интерфейс не найден'
    fail=1
fi
echo 'Проверка имён не подтверждает владение, питание или регистрацию в сети.'
exit "$fail"
