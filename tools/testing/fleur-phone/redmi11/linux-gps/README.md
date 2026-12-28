# Автономный GNSS для Miel

В этой версии приёмником управляет Linux. Системная служба fleur-gps
обрабатывает запросы плитки Phosh, запускает fleur-mnld и проверяет
открытие L1 по gps422_l1. При blocked:-116 запрос отклоняется.
Автономная копия mnld использует библиотеки MediaTek из локальной прошивки.
Не распространяйте каталог runtime с чужими устройствами.

Процесс mnld получает только /dev/stpgps и свой каталог GPS, без сети
Android. Служба engine передаёт GGA и RMC в существующий фильтр NMEA
для GeoClue и Log GPS. Служба fleur-waygps в сетевом пространстве Waydroid
слушает запросы fleur-hidl421 и передаёт ему новые пакеты MediaTek при
активном запросе. Для получения координат в Android нужно включить
геолокацию и разрешить её приложению. Сам GPS включается в Phosh.
Сеанс Android при этом не запускается.

## Проверка после перезагрузки

Запустите GPS на открытом месте, до запуска Waydroid. Проверьте открытие
L1 и рост счётчика NMEA в панели GPS. Дождитесь координат. Затем откройте
приложение с доступом к геолокации в Waydroid. После остановки Waydroid
счётчик NMEA в Phosh должен продолжать расти.

```sh
sudo cat /sys/module/conn405/parameters/{gps412_state,gps422_l1}
systemctl status fleur-gps fleur-mnld fleur-waygps
sudo journalctl -b -u fleur-mnld -u fleur-gps -u fleur-waygps
```

## Сборка и проверка

Запускать из linux-gps на исходном Miel. Для извлечения библиотек нужен
смонтированный rootfs Waydroid. При обычной работе он не требуется.

```sh
bash build.sh
python3 runtime.py runtime
bash check.sh
python3 -B test.py
sudo unshare --net python3 -B test_bridge.py
```

Установка выполняется один раз через sudo bash stage.sh и sudo bash install.sh.
Для возврата к сохранённой конфигурации выполните sudo bash rollback.sh
из этой папки и перезагрузите телефон. Резервная копия находится в
/var/backups/fleur-gps-before-linux. Откат заменяет также конфигурацию LXC
на сохранённую при установке.
