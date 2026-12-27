# Выход Waydroid через мобильную сеть

`fleur-waydroid-cellular` ограничивает пересылку с `waydroid0` интерфейсами
`ccmni*`, блокирует IPv6 и доступ к службам хоста, кроме DHCP.
При наличии IPv4 policy routing таблица 12400 получает маршрут через активный
`ccmniN` и резервный маршрут типа unreachable. DNS шлюза перенаправляется
на DNS активного Bearer из ModemManager. При отсутствии DNS запросы
к шлюзу блокируются.

Служба устанавливается перед `waydroid-container`. Файл конфигурации зависимости
размещается в `/etc/systemd/system/waydroid-container.service.d/`, обработчик
NetworkManager в `/etc/NetworkManager/dispatcher.d/`. Скрипт размещается в
`/usr/local/sbin/`, unit в `/etc/systemd/system/`.

Для отдельной маршрутизации нужны `CONFIG_IP_ADVANCED_ROUTER` и
`CONFIG_IP_MULTIPLE_TABLES`. Без них фильтр продолжает блокировать выход через
Wi-Fi, но при основном маршруте Wi-Fi доступ через LTE может отсутствовать.

Проверка в QEMU использует статический ARM64 BusyBox и ARM64 iproute2 с его
библиотеками. `test-route-init` запускается как `/init` в initramfs. Маркер
`FLEUR_ROUTE_QEMU_OK` подтверждает выбор отдельной таблицы и отсутствие
перехода на основной маршрут после удаления мобильного маршрута.

Если Android netd не создал рабочий маршрут, служба
`fleur-waydroid-android-route` восстанавливает IPv4-маршрут для локальных
сокетов Android при запуске контейнера. При работающем маршруте она не меняет
правила. Скрипт размещается в `/usr/local/sbin/`, unit в
`/etc/systemd/system/`. Служба запускается как зависимость Waydroid.

## MAX в Phosh

`max/install-icons.py` размещает max-apk и max-web в папке MAX. У web-клиента
сохранён исходный идентификатор fleur-max-deb.desktop. Для APK используется
fleur-max-apk.desktop со штатной командой Waydroid. В исходном ярлыке
waydroid.ru.oneme.app.desktop задан NoDisplay=true, поскольку при разблокировке
Android его поле Name заполняется заново. Подгонка размера
Phoc включена только для окна chrome-web.max.ru__-Default.

Клиент max-web запускает Chromium через `fleur-max.socket` и
`fleur-max@.service`. Профиль в /var/lib/fleur-max остаётся после выхода.
Bubblewrap скрывает домашний каталог, системную шину, общие загрузки и
устройства хранения. Клиенту доступен Wayland. Отдельное сетевое пространство
fleur-max использует ту же таблицу 12400 и DNS модема, что и Waydroid.
Если маршрут модема пропадает, трафик блокируется. Правила Waydroid действуют
на контейнер целиком. Разрешения на медиа у APK проверяются в Android.

`max/test-routes.sh` запускают с подключёнными Wi-Fi и модемом при работающих
Waydroid и сети max-web. Скрипт проверяет оба входных интерфейса и временно
запрещает в таблице 12400 только тестовый адрес 198.51.100.93.
