# Debian на Miel с ядром 6.18.71-fleur

Для новой ветки используйте [сборку и проверки Linux 7.4](PORT-7.4.md).

Для сборки нужен локальный комплект платы. В `reference` укажите проверенный
Android boot v2 с Debian 6.16.4-fleur #19, кнопкой Power и Wi-Fi v410.
В `archive` укажите локальный `external-6.18.71.tar.gz` с исходниками
25 модулей и скриптом `make-ext`. Проверка SHA-256 архива обязательна.
Адаптация Gen4m к параметру `radio_idx` уже есть в архиве. Для сравнения
с исходным драйвером сохранён `gen4m-6.18.71.diff`.

Образ наследует файлы initramfs конкретного телефона. Храните его и
резервную копию вне Git с доступом только для владельца. Для проверки
нужны ARM64 BusyBox, QEMU, cpio, kmod и библиотеки с iptables ARM64
из [инструкции Netfilter](../fleur-netfilter/README.md).

## Сборка из корня проекта

```bash
set -eu
umask 077
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION=
out=$(mktemp -d)
lab=tools/testing
make O="$out/build" fleur_defconfig
make -j8 O="$out/build" Image.gz modules mediatek/mt6781-xiaomi-fleur.dtb
make O="$out/build" INSTALL_MOD_PATH="$out/rootfs" modules_install
bash "$lab/fleur-boot/prepare-external.sh" "$archive" "$out"
bash "$out/make-ext" modules
bash "$lab/fleur-boot/build-lte.sh" "$out/build" "$out/lte"
image="$out/build/arch/arm64/boot/Image"
python3 -B "$lab/fleur-boot/pack.py" "$reference" "$image" "$out/external" "$out/boot.img"
```

`pack.py` сохраняет DTB рабочего телефона с наложенными изменениями для
дисплея, обновляет версию в проверке SD и заменяет все модули initramfs.
Сверяет формат, порядок загрузки, зависимости, интерфейс питания MD1,
присутствие RTC и KEY_POWER. Скрипт отказывается перезаписывать файл.
DTB из цели make служит отдельной проверкой сборки дерева.

## Проверки без обращения к телефону

```bash
bash "$lab/fleur-power/test-rtc.sh"
mkdir "$out/key" "$out/ccif"
bash "$lab/fleur-power/run-power-key.sh" "$out/external/pwrap" "$out/build" "$busybox" "$out/key"
bash "$lab/fleur-lte/run-md1-ccif.sh" "$out/build" "$busybox" "$out/ccif"
bash "$lab/fleur-netfilter/run-qemu.sh" "$image" "$armroot" "$busybox" "$out/net"
bash "$lab/fleur-boot/test-binder-qemu.sh" "$image" "$busybox" "$out/binder"
bash "$lab/fleur-boot/test-lte.sh" "$image" "$out/lte/boot-6.18.71-fleur" "$busybox" "$out/lte-test"
python3 -B "$lab/fleur-boot/test-boot.py" "$out/boot.img"
```

QEMU virt проверяет загрузку ядра из собранного образа и синтаксис
сценариев initramfs без запуска инициализации платы. В отдельном тесте
загрузка поставщика MD1 на другой плате и CCCI без поставщика должна
завершаться штатным отказом. Реальные SD, PWRAP, Wi-Fi, LTE, сенсор,
экран и аппаратные часы проверяются на телефоне.
Тест Binder монтирует binderfs, проверяет узлы `binder`, `hwbinder`,
`vndbinder` и версию протокола. После установки ядра Waydroid должен
обнаружить их сам; загрузка контейнера требует отдельной проверки на телефоне.

## Установка и откат

На SD рядом со старым комплектом `/usr/local/lib/fleur-lte/boot` нужен
каталог `boot-6.18.71-fleur` из результата сборки LTE. В него копируется
`ram-manifest.sha256` из прежнего комплекта на том же устройстве.
Проверяйте хеши из `modules.json` до обновления `fleur-cellular-start.py`.
Сценарий выбирает каталог по версии запущенного ядра, при неизвестной
версии прекращает запуск. Обе версии используют прежние службы Debian.

Установите также `lib/modules/6.18.71-fleur` из `rootfs` без ссылок на
каталог сборки на ПК. Проверьте `depmod` и встроенный FT3418.
Старые модули и каталог `boot` остаются на месте. Перед записью убедитесь,
что подключено одно нужное устройство, загрузчик разблокирован, активен B
и образ помещается в `boot_b`. Сохраните рабочий образ B для возврата
на 6.16.4. Сценарии в этом каталоге не прошивают устройство и не меняют
слоты.
