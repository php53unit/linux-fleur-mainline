# Установленные файлы Miel вне Git

Сверка 29 декабря 2026 года с коммитом `ece6afbbd`. Все 127 файлов
[redmi11](../redmi11/) совпали с исходниками телефона. Из системных и пользовательских
каталогов добавлены восемь файлов или их изменения. Снимок не участвует
в сборке ядра и ничего не устанавливает автоматически.

| Что обнаружено | Происхождение и проверка |
| --- | --- |
| microSD, 29 декабря | Новые [служба](microsd/miel-sd.service) и [правило udev](microsd/99-miel-sd.rules.in). Модуль из установки совпал со сборкой на ПК. |
| GTPulse, 28 декабря | [Патч ярлыка](desktop/glasstechchat.desktop.diff) меняет команду запуска и значок из [локальной сборки](../redmi11/build-gtpulse-arm64.py). |
| Xfce Terminal, 28 декабря | [Скрипт запуска](desktop/xfce4-terminal) и [патч ярлыка](desktop/xfce4-terminal.desktop.diff) используют пользовательскую установку ARM64. |
| Docker, 28 декабря | [Параметры демона](docker/daemon.json), [правила моста](docker/fleur-docker.nft) и [дополнение systemd](docker/40-fleur-network.conf) образуют один комплект. |

Время изменения и содержимое файлов подтверждают состав установки.
По этим данным нельзя достоверно установить автора каждой правки.

## microSD

На телефоне включена `/etc/systemd/system/miel-sd.service`. Она проверяет
слот A, версию ядра, контроллер UFS и наличие PWRAP. При уже загруженном
`miel_sd` повторного запуска нет. При сверке модуль был загружен, карта
смонтирована. Перезагрузку и извлечение карты не проверяли.

В `/etc/udev/rules.d/99-miel-sd.rules` вместо `@SD_FS_UUID@` используется
UUID файловой системы ext4 конкретной карты. У корня UFS и карты совпадают
метки. Важно сохранить проверки UUID, контроллера `11240000.mmc` и
`/run/fleur-ufs`. Подстановка исходного UUID восстановила точный файл
телефона. В шаблоне нет идентификатора устройства. Правило запускает
монтирование только при добавлении раздела, с параметрами
`rw,errors=remount-ro,nosuid,nodev,noexec`. Шаблон с маркером не устанавливают.

[Исходник](microsd/miel-sd.c) и [Makefile](microsd/Makefile) происходят из
внешней сборки на ПК. Для воспроизведения из корня репозитория нужны
готовый каталог сборки ядра 6.18.71-fleur №18 в `KDIR` и путь к
`Module.symvers` соответствующей сборки PWRAP в `PWRAP_SYMVERS`.
Сохранена исходная структура включения заголовков. Команды собирают
модуль в отдельном каталоге без загрузки в ядро.

```sh
set -eu
src=tools/testing/fleur-phone/installed/microsd
work=$(mktemp -d)
mkdir -p "$work/kernel/sd" "$work/pwrap"
cp "$src/Makefile" "$src/miel-sd.c" "$work/kernel/sd/"
cp tools/testing/fleur-lte/pwrap-base/pwrap/board.h \
   tools/testing/fleur-lte/pwrap-base/pwrap/miel-pwrap.h "$work/pwrap/"
printf 'obj-m := kernel/sd/\n' > "$work/Makefile"
awk '$2 == "miel_pwrap_sd"' "$PWRAP_SYMVERS" > "$work/pwrap.symvers"
test "$(wc -l < "$work/pwrap.symvers")" = 1
make -C "$KDIR" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- \
    M="$work" KBUILD_EXTRA_SYMBOLS="$work/pwrap.symvers" modules
sha256sum "$work/kernel/sd/miel-sd.ko"
```

SHA-256 установленного `/usr/local/lib/miel-sd/miel-sd.ko` и повторной
сборки с GCC 13.3.0 совпал с
`edb10fe095b58cc24586a8b5a4371b9da77eb217b2643e627866cded146f0a3b`.

## Ярлыки и Docker

Патчи применяются с `-p1` к копиям файлов из каталогов
`~/git/redmi11/.gtpulse-build/root/usr/share/applications` и
`~/.local/opt/xfce4-terminal/usr/share/applications`. Оба результата
совпали с файлами в `~/.local/share/applications`. Xfce Terminal использует
`~/.local/bin/xfce4-terminal`. Пути рассчитаны на пользователя `phosh`.

На телефоне оба файла конфигурации Docker находятся в `/etc/docker/`,
а `40-fleur-network.conf` в `/etc/systemd/system/docker.service.d/`.
Демон отключает собственную настройку iptables и маскарадинга.
Правила nftables задают выход для `docker0` через `wlan0` и `ccmni*`
с подсетью `172.17.0.0/16`. Перед использованием на другой системе
нужно проверить подсеть, интерфейсы и существующие правила.
Проверены `dockerd --validate` и `nft --check` без применения правил.

## Что уже воспроизводится

- Изменения `fleur-cellular-start.py` для корня UFS получаются из
  [сборщика](../../fleur-boot/ufs/build-root.py) и [проверки UFS](../../fleur-boot/ufs/root-cellular-guard.txt).
  Активный `fleur-ccci-bridge.service` из `/etc/systemd/system` совпадает
  с Git. Более старая копия из `/usr/local/lib/fleur-lte` не используется.
- В двух файлах [моста GNSS](../../fleur-gps/bridge/) подставлены UID.
  Правило устройства создаёт [установщик](../../fleur-gps/install-android412.py).
  Оба ярлыка «Движения» воспроизводятся из [install.sh](../redmi11/motion-viewer/install.sh).
- Скрипты клавиатуры и Log GPS, восемь раскладок и код «Движения»
  совпали со снимком. Контрольные суммы Phoc и модуля свайпов совпали
  с [манифестом](../redmi11/pc-20261228-phosh/INSTALLED.sha256).
