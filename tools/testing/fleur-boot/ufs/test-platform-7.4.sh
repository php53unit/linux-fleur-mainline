# SPDX-License-Identifier: GPL-2.0-only
# Запускается в отдельной оболочке QEMU. Весь макет расположен в RAM.
set -eu
base=/fixture
ctrl=$base/sys/devices/platform/soc/11270000.ufshci
bus=$base/sys/bus/platform
driver=$bus/drivers/ufshcd-mtk
stage=$base/sys/module/miel_ufs_start/parameters/stage
fixture_disk=$ctrl/host2/target2:0:0/2:0:0:0/block/sdc
mkdir -p "$base/proc/device-tree/chosen" "$base/sys/block" "$fixture_disk" \
    "$bus/devices/11cc0000.ufs_mphy" "$driver" "$bus/drivers/miel-ufs-clocks/ufs-clocks" \
    "$base/sys/module/miel_ufs_start/parameters"
printf 'xiaomi,miel\000mediatek,mt6781\000' >"$base/proc/device-tree/compatible"
printf 'msdc1\000' >"$base/proc/device-tree/chosen/xiaomi,miel-v9-root"
ln -s "$ctrl" "$bus/devices/11270000.ufshci"
ln -s "$driver" "$bus/devices/11cc0000.ufs_mphy/driver"
ln -s "$ctrl" "$driver/11270000.ufshci"
sed -e 's|/sys/|/fixture/sys/|g' -e 's|/proc/|/fixture/proc/|g' /platform >"$base/platform"
. "$base/platform"

insmod() {
    case "$1" in
        /miel-ufs-start.ko) attempts=$((attempts + 1)) ;;
        /miel-ufs-clocks.ko) [ "$(cat "$stage")" = 1 ] || exit 1 ;;
        *) exit 1 ;;
    esac
}
sleep() {
    [ "$1" = 1 ] || exit 1
    case "$(cat "$stage")" in
        2) [ "$scenario" != write_failure ] || ln -sf /dev/full "$stage" ;;
        3)
            ticks=$((ticks + 1))
            [ "$ticks" -le 15 ] || exit 1
            if [ "$scenario" = late ]; then
                if [ "$ticks" = 2 ]; then ln -s "$driver" "$ctrl/driver"; fi
                if [ "$ticks" = 4 ]; then ln -s "$fixture_disk" "$base/sys/block/sdc"; fi
            fi ;;
        *) exit 1 ;;
    esac
}
for scenario in ready late no_binding wrong_driver no_disk wrong_disk write_failure; do
    attempts=0
    ticks=0
    rm -f "$ctrl/driver" "$base/sys/block/sdc" "$stage"
    case "$scenario" in
        wrong_driver) ln -s "$bus/drivers/miel-ufs-clocks" "$ctrl/driver" ;;
        no_binding|late) ;;
        *) ln -s "$driver" "$ctrl/driver" ;;
    esac
    case "$scenario" in
        wrong_disk) ln -s "$base/sys/devices/platform" "$base/sys/block/sdc" ;;
        no_disk|late) ;;
        *) ln -s "$fixture_disk" "$base/sys/block/sdc" ;;
    esac
    if start_platform; then result=ok; else result=fail; fi
    [ "$attempts" = 1 ]
    case "$scenario:$result:$ticks" in
        ready:ok:0|late:ok:4|write_failure:fail:0|no_binding:fail:15|wrong_driver:fail:15|no_disk:fail:15|wrong_disk:fail:15) ;;
        *) echo "MIEL74 unexpected $scenario $result $ticks"; exit 1 ;;
    esac
    echo "MIEL74_UFS $scenario $result $ticks"
done
echo MIEL74_UFS_TEST_OK
