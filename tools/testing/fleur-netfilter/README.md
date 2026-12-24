# Netfilter для Fleur

В работающем ядре Debian отключены NF_TABLES, NF_CONNTRACK и XTABLES.
Из-за этого iptables-nft сообщает «Protocol not supported», а
iptables-legacy не находит ip_tables.

Фрагмент включает nftables для IPv4 и IPv6, conntrack, NAT, masquerade,
совместимость с расширениями xtables и таблицы legacy. Подсистемы встроены
в ядро. Правила межсетевого экрана фрагмент не создаёт.

## Сборка

Нужны инструменты сборки ядра и кросс-компилятор ARM64. Передайте исходный
конфиг работающего ядра и путь к новому каталогу результата.

```sh
bash tools/testing/fleur-netfilter/build.sh "$base_config" "$build"
```

Скрипт проверяет, что Kconfig сохранил запрошенные параметры. Результат
находится в `$build/arch/arm64/boot/Image.gz`. Версия ядра получает суффикс
`-fleur-netfilter`.

## Проверка QEMU

Нужны qemu-system-aarch64, cpio, статический BusyBox ARM64 и извлечённые
пакеты ARM64 iptables с библиотеками libxtables, libmnl, libnftnl,
libip4tc, libip6tc и libc. Корень пакетов передаётся как `armroot`.

```sh
bash tools/testing/fleur-netfilter/run-qemu.sh     "$build/arch/arm64/boot/Image" "$armroot" "$busybox" "$test_out"
```

Сценарий запускает реальные iptables и ip6tables в отдельной виртуальной
машине. Проверяет список правил, счётчик ICMP, conntrack, NAT и legacy.
Журнал сохраняется в `$test_out/qemu.log`. Правила на хосте и телефоне
не меняются.

## Перенос на телефон

Этот результат содержит ядро, отдельный загрузочный образ не подготовлен.
Перед включением в образ нужно пересобрать внешние модули Fleur под новую
версию и конфигурацию ядра, включая модули PWRAP, Wi-Fi, графики и LTE.
Проверить их зависимости и содержимое initramfs, затем отдельно проверить
загрузку из B. Старые модули с другой версией ядра не загрузятся.
