# SPDX-License-Identifier: GPL-2.0-only
# Только физическая плата. Виртуальный стенд не входит в boot-образ.
start_platform() {
    [ "$(uname -r)" = 6.18.71-fleur ] || return 1
    tr '\000' '\n' </proc/device-tree/compatible | grep -qx xiaomi,miel || return 1
    tr '\000' '\n' </proc/device-tree/compatible | grep -qx mediatek,mt6781 || return 1
    insmod /miel-ufs-clocks.ko || return 1
    test -d /sys/bus/platform/drivers/miel-ufs-clocks/*ufs-clocks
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
