# Кандидат только для модели. Все остальные проверки v351 остаются обязательными.
case "$#" in
    24) ;;
    25)
        set -- mblock-*-SCP-reserved
        test "$#" -eq 1 && test -d "$1" || exit 1
        test "$(hex "$1/reg")" = 000000009fc000000000000000300000
        test -f "$1/no-map" && test ! -s "$1/no-map" || exit 1
        test ! -e "$1/reusable"
        ;;
    *) exit 1 ;;
esac
# Не принимаем неоднозначные номера или подмену имени через лишний префикс.
seen=' '
for dir in mblock-*; do
    tail_name=${dir#mblock-}
    index=${tail_name%%-*}
    case "$index" in ''|*[!0-9]*|0?*) exit 1 ;; esac
    case "$seen" in *" $index "*) exit 1 ;; esac
    seen="$seen$index "
    label=${tail_name#*-}
    case "$label" in
        dramc-rk0|dramc-rk1|SCP-reserved) ;;
        *) awk -v n="$label" '$1 == n {found=1} END {exit !found}' ../memory-layout ;;
    esac
done
