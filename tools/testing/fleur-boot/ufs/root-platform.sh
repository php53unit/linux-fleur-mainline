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
    echo 3 >"$stage"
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
