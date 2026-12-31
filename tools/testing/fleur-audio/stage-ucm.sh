#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Подготовить профиль в отдельном каталоге пакета.
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
root=$(realpath -e "${1:?укажите пустой каталог пакета}")
test -z "$(ls -A "$root")"
dest="$root/usr/share/alsa/ucm2"
install -D -m 644 "$lab/ucm2/Miel/MT6781/MielMT6781.conf" "$dest/Miel/MT6781/MielMT6781.conf"
install -D -m 644 "$lab/ucm2/Miel/MT6781/HiFi.conf" "$dest/Miel/MT6781/HiFi.conf"
install -D -m 644 "$lab/ucm2/Miel/MT6781/VoiceCall.conf" "$dest/Miel/MT6781/VoiceCall.conf"
mkdir -p "$dest/conf.d/simple-card"
ln -s ../../Miel/MT6781/MielMT6781.conf "$dest/conf.d/simple-card/MielMT6781.conf"
ln -s ../../Miel/MT6781/MielMT6781.conf "$dest/conf.d/simple-card/Miel MT6781.conf"
