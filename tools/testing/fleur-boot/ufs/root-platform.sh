# SPDX-License-Identifier: GPL-2.0-only
# Устанавливаем UFS по той же последовательности, что в сервисном A.
start_platform() {
    [ "$(uname -r)" = 6.18.71-fleur ] || return 1
    tr '\000' '\n' </proc/device-tree/compatible | grep -qx xiaomi,miel || return 1
    tr '\000' '\n' </proc/device-tree/compatible | grep -qx mediatek,mt6781 || return 1
    [ "$(tr -d '\000' </proc/device-tree/chosen/xiaomi,miel-v9-root)" = msdc1 ] || return 1
    [ ! -e /sys/module/miel_sd ] && [ ! -e /sys/module/miel_pwrap ] || return 1
    insmod /miel-ufs-start.ko || return 1
    stage=/sys/module/miel_ufs_start/parameters/stage
    echo 1 >"$stage" || return 1
    insmod /miel-ufs-clocks.ko || return 1
    test -d /sys/bus/platform/drivers/miel-ufs-clocks/*ufs-clocks || return 1
    echo 2 >"$stage" || return 1
    test -L /sys/bus/platform/devices/11cc0000.ufs_mphy/driver || return 1
    sleep 1
    echo 3 >"$stage" || return 1
    wait_ufs_ready
}

wait_ufs_ready() {
    # Создание узла и ссылок в sysfs опережает завершение probe.
    # Не повторяем этап 3. Дожидаемся диска именно у ожидаемого контроллера.
    local ctrl=/sys/bus/platform/devices/11270000.ufshci
    local driver=/sys/bus/platform/drivers/ufshcd-mtk
    local left=15 disk
    while :; do
        if [ -L "$ctrl/driver" ] &&
           [ "$(readlink -f "$ctrl/driver")" = "$driver" ] &&
           [ "$(readlink -f "$driver/11270000.ufshci")" = "$(readlink -f "$ctrl")" ]; then
            for disk in /sys/block/sd*; do
                [ -d "$disk" ] && is_ufs "$disk" && return 0
            done
        fi
        [ "$left" -gt 0 ] || break
        left=$((left - 1))
        sleep 1 || return 1
    done
    echo "MIEL-UFS controller or disk unavailable" >&2
    return 1
}

is_ufs() {
    case "$(readlink -f "$1")" in
        /sys/devices/platform/11270000.ufshci/host*/target*/*/block/sd*|\
        /sys/devices/platform/soc/11270000.ufshci/host*/target*/*/block/sd*)
            test -d /sys/bus/platform/drivers/ufshcd-mtk/11270000.ufshci ;;
        *) return 1 ;;
    esac
}

finish() {
    # Сохраняем результат на консоли. Здесь нет команд прошивки или оболочки.
    :
}
