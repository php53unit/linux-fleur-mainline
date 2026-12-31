#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Выполняется без сети и доступа к сеансу пользователя внутри bubblewrap.
set -euo pipefail
export CC=gcc
export CFLAGS="-O2 -fstack-protector-strong -fstack-clash-protection -D_FORTIFY_SOURCE=2 -mbranch-protection=standard"
export LDFLAGS="-Wl,-z,relro,-z,now"
dpkg-source --no-check -x /source/*.dsc src
patch --batch --forward -d src -p1 --fuzz=0 < /kit/"$1".diff
opts=(--prefix=/usr --libdir=lib/aarch64-linux-gnu --sysconfdir=/etc
      --wrap-mode=nodownload --buildtype=plain -Db_pie=true)

case "$1" in
pipewire)
    meson setup build src "${opts[@]}" -Dauto_features=disabled -Ddbus=disabled \
        -Dflatpak=disabled -Dtests=disabled -Dexamples=disabled -Dpipewire-jack=disabled \
        -Dpipewire-v4l2=disabled -Dsystemd-user-service=disabled -Dsession-managers= \
        -Dspa-plugins=enabled -Dalsa=enabled -Dudev=enabled -Dcompress-offload=enabled \
        -Dudevrulesdir=/usr/lib/udev/rules.d
    target=spa/plugins/alsa/libspa-alsa.so
    ninja -C build -j2 "$target"
    gcc -D_GNU_SOURCE -DHAVE_ALSA_UCM -DHAVE_READLINK -Ibuild -Isrc -Isrc/include \
        -Isrc/spa/include -Ibuild/spa/include -Isrc/spa/include-private \
        -Isrc/spa/plugins/alsa/acp /kit/test-acp.c build/spa/plugins/alsa/acp/libacp.a \
        -lasound -lm -o test-acp
    ./test-acp
    ;;
phosh)
    meson setup build src "${opts[@]}" --libexecdir=libexec -Dtests=true \
        -Dphoc_tests=disabled -Dlockscreen-plugins=false -Dquick-setting-plugins=true
    # Как в Debian, оставляем XML без обработки xmllint для обёртки Fleur.
    PATH=/nonexistent /usr/bin/ninja -C build src/phosh-resources.{c,h} \
        subprojects/libcall-ui/src/cui-resources.{c,h}
    target=src/phosh
    ninja -C build -j2 "$target" tests/test-audio-settings
    ;;
*) exit 2 ;;
esac
strip --strip-unneeded -o result "build/$target"
dynamic=$(readelf -d result)
if grep -Eq 'RPATH|RUNPATH' <<<"$dynamic"; then
    echo "В сборке остались нестандартные пути библиотек" >&2
    exit 1
fi
