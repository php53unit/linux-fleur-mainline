#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
src=$(realpath "${PHOSH_SRC:?Задайте каталог Phosh 0.46.0}/src")
out=$(realpath -m "${1:?Укажите каталог сборки}")
mkdir -p "$out"
stage=$(mktemp -d "$out/build.XXXXXXXX")
base="$src/../plugins/scaling-quick-setting"
cd "$stage"

# Собираем рядом со штатной плиткой. Имена типов GObject, точка входа GIO
# и пути ресурсов должны отличаться и при одновременной загрузке обоих модулей.
cp -r "$base"/{icons,*.ui,*.h,*.c,*.gresources.xml} .
patch --batch --fuzz=0 -p1 < "$here/pair.diff"
sed -i -e 's/PhoshScalingQuickSetting/PhoshFleurPairQuickSetting/g' \
       -e 's/PhoshScaleRow/PhoshFleurPairScaleRow/g' \
       -e 's/scaling_quick_setting/fleur_pair_quick_setting/g' \
       -e 's/SCALING_QUICK_SETTING/FLEUR_PAIR_QUICK_SETTING/g' \
       -e 's/phosh_scale_row/phosh_fleur_pair_scale_row/g' \
       -e 's/SCALE_ROW/FLEUR_PAIR_SCALE_ROW/g' \
       -e 's|scaling-quick-setting/|fleur-pair-quick-setting/|g' \
       *.c *.h *.ui *.gresources.xml

# Для внешней сборки нужны тип монитора и экспортируемые функции Phosh.
# Заголовки сгенерированных протоколов здесь нужны только для указателей.
sed '/^#include "phosh-\(enums\|wayland\)\.h"/d' "$src/monitor/monitor.h" > monitor.h
cp "$here/plugin-shell.h" .
echo '#define PHOSH_PLUGIN_EXTENSION_POINT_QUICK_SETTING_WIDGET "phosh-quick-setting-widget"' > phosh-plugin.h
glib-compile-resources --generate-source --c-name=fleur_pair --target=resources.c *.gresources.xml
name=libphosh-plugin-fleur-pair-quick-setting.so
"${CC:-aarch64-linux-gnu-gcc}" -O2 -Wall -Werror -Wno-unused-parameter -shared -fPIC -nostdlib \
  -I. -I"$src" $(pkg-config --cflags gtk+-3.0 gio-unix-2.0) \
  ${HANDY_CFLAGS:-$(pkg-config --cflags libhandy-1)} \
  -DPLUGIN_NAME='"fleur-pair-quick-setting"' -DGETTEXT_PACKAGE='"phosh"' \
  -include float.h -include math.h *.c -o "$out/$name"
cp monitor.h "$out/"
cp "$here/fleur-pair-quick-setting.plugin" "$out/"
