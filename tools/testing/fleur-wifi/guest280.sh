# Извлекаем исходные функции в каталог сборки без изменения архива.
cp "$archive/slot-b-v53-wifi/src/pwrap/"{operations.h,vcn.h,miel-pwrap.h} .
sha256sum -c - <<'SUMS'
6bd03bfb124fb46d549bb7ee58a1f21b7538b6467359d65c5fe11996dc29d63a  operations.h
9d653cc3ad347cc4cdb22796dd238e3cf9a0f5b7bb17faceff8fb5148de37260  miel-pwrap.h
08bfd210d6d676e0c9aa07fc7859d35d1ec774d0cb45e3f7c4f327d41abd7ef4  vcn.h
SUMS
sed -n '/^static int radio_locked(/,/^}/p; /^int miel_pwrap_snapshot(/,/^}/p' operations.h >snapshot280.inc
sed -n '/^enum vcn_id /p; /^static int vcn_state(/,/^}/p' vcn.h >>snapshot280.inc
