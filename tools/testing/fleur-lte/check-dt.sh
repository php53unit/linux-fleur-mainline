#!/bin/sh
# Проверяет только метаданные дерева устройств, без доступа к регистрам.
set -u
root=${1:-/sys/firmware/devicetree/base}
if [ ! -d "$root" ]; then
    echo 'Дерево устройств недоступно' >&2
    exit 2
fi
failed=0
for compat in mediatek,mddriver mediatek,ap_ccif0 mediatek,md_ccif0 mediatek,md_ccif4 mediatek,sleep; do
    file=$(find "$root" -name compatible -type f -exec grep -a -l -F "$compat" {} + 2>/dev/null | head -n 1)
    node=${file%/compatible}
    if [ -z "$node" ]; then
        echo "$compat: узел отсутствует"
        failed=1
        continue
    fi
    status=okay
    if [ -f "$node/status" ]; then status=$(tr -d '\000' < "$node/status"); fi
    echo "$compat: $node status=$status"
    if [ "$compat" = mediatek,mddriver ]; then
        case "$status" in okay|ok) ;; *) failed=1 ;; esac
        for prop in reg interrupts; do
            bytes=0
            if [ -f "$node/$prop" ]; then bytes=$(wc -c < "$node/$prop"); fi
            echo "  $prop: $bytes байт"
            if [ "$bytes" -eq 0 ]; then failed=1; fi
        done
        if [ -f "$node/clock-names" ]; then
            printf '  clock-names: '
            tr '\000' ' ' < "$node/clock-names"
            echo
        fi
        for prop in mediatek,md_id mediatek,cldma_capability mediatek,mdhif_type; do
            if [ -f "$node/$prop" ]; then
                printf '  %s: ' "$prop"
                od -An -tx1 "$node/$prop"
            else
                echo "  $prop: отсутствует"
            fi
        done
    fi
done
echo 'Владение и аппаратное состояние этой проверкой не подтверждаются.'
exit "$failed"
