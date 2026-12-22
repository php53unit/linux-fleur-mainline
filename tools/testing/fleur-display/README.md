# Экспериментальный дисплей Fleur / Miel

Профиль рассчитан на штатный AMOLED 1080×2400 с DSC. Поддержаны два
варианта панели из дерева загрузчика. Электрическая работа и восстановление
после сна на устройстве пока не подтверждены.

Overlay предназначен для штатного FDT из boot-b-v410-wifi.img. Он использует
его пути и ссылки на часы. Не применять к другим деревьям. Исходный boot
содержит рабочую среду Debian и Wi-Fi в initramfs. Упаковщик сохраняет её.

## Сборка

Собрать Image с конфигурацией рабочей сборки Wi-Fi и включёнными
DRM_MEDIATEK, DRM_PANEL_XIAOMI_FLEUR, MTK_IOMMU, MTK_SMI,
MTK_SCPSYS_PM_DOMAINS и PHY_MTK_MIPI_DSI. При сборке передать
`LOCALVERSION=`, чтобы версия совпала с модулями initramfs
(`6.16.4-fleur`), затем проверить `make kernelrelease`. В примере BUILD обозначает
каталог сборки, BASE — исходный boot-образ.

```sh
DTC="$BUILD/scripts/dtc"
"$DTC/dtc" -q -@ -I dts -O dtb -o /tmp/fleur-display.dtbo \
  arch/arm64/boot/dts/mediatek/mt6781-fleur-display-experimental.dtso
python3 tools/testing/fleur-display/pack.py "$BASE" \
  "$BUILD/arch/arm64/boot/Image" /tmp/fleur-display.dtbo \
  "$DTC/fdtoverlay" /tmp/boot-b-fleur-display-experimental.img
```

## Проверка на телефоне

Сохранить исходный boot_b и проверить доступность fastboot по USB. Сначала
проверить возможность временной загрузки через fastboot boot. При отказе
загрузчика сохранить рабочий раздел и вернуться к обычной загрузке.
После запуска проверить `/dev/dri`, `/sys/class/drm`, сообщения DRM,
IOMMU и DSI, изображение на экране, изменение яркости и сон/пробуждение.
Восстановление требует доступа к загрузчику по USB.

Для диагностики без Wi-Fi можно собрать ramdisk с выводом DRM в USB ACM.
Сначала извлечь ramdisk из проверенного boot v2 и передать его генератору
`diagnostic-ramdisk.py`, затем указать результат через `pack.py --ramdisk`.
Запись boot_b заменяет загрузочный раздел. Перед тестом сохранить рабочий
образ и проверить доступность fastboot для отката. Временный `fastboot boot`
на проверенном загрузчике не обеспечил запуск переданного ramdisk.
