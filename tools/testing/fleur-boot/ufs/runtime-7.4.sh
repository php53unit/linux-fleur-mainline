# SPDX-License-Identifier: GPL-2.0-only
# Сценарий включается в init после проверки корня и создания /run/fleur-ufs.
runtime74=/run/fleur-ufs
units74=/run/systemd/system

stage_lte74() {
    dest74="$runtime74/boot-7.4.0-fleur"
    manifest74=/newroot/usr/local/lib/fleur-lte/boot-6.18.71-fleur/ram-manifest.sha256
    [ -f "$manifest74" ] && [ ! -L "$manifest74" ] || return 1
    [ "$(sha256sum "$manifest74" | cut -d' ' -f1)" = cfb0703fd30aecab5eb276b7af17fc1ee31519f1f67dc8b0d7e1cca02a4b3b0d ] || return 1
    mkdir -m 700 "$dest74" || return 1
    cp /fleur-md1-provider.ko /fleur-ccci.ko /fleur-md1-start.py /modules.json "$manifest74" "$dest74/"
}

stage_tiny74() {
    # Старый манифест и исполняемый файл адаптера должны принадлежать паре №18.
    sensor74=/newroot/usr/local/libexec/fleur-sensors
    manifest74="$sensor74/verified.sha256"
    [ -f "$manifest74" ] && [ ! -L "$manifest74" ] || return 1
    [ "$(sha256sum "$manifest74" | cut -d' ' -f1)" = 0dcd5a39300424f7135dda2cdae58c77fcf92c4efdc3bc6462666108c327d769 ] || return 1
    [ "$(sha256sum "$sensor74/start" | cut -d' ' -f1)" = 94f93bd48c682cd9d3d34a3660828e6a7002574faa21155451a91500b2fd65b5 ] || return 1
    cp /tiny74.sha256 "$runtime74/" || return 1
    mount -o bind "$runtime74/tiny74.sha256" "$manifest74" || return 1
    mount -o remount,bind,ro "$manifest74" || return 1
    cp /fleur_tinysys.ko "$runtime74/"
}

stage_sd74() {
    # Сохраняем выбор пользователя, в том числе отключённую службу.
    [ -L /newroot/etc/systemd/system/multi-user.target.wants/miel-sd.service ] || return 0
    [ "$(sha256sum /newroot/etc/systemd/system/miel-sd.service | cut -d' ' -f1)" = 9ae68b8665107b8de349dfd505ea8e7c21a33bb707441029055628881fb7607c ] || return 1
    cp /miel-sd.ko "$runtime74/" || return 1
    cp /miel-sd74.service "$units74/" || return 1
    mkdir -p "$units74/multi-user.target.wants" || return 1
    ln -s ../miel-sd74.service "$units74/multi-user.target.wants/miel-sd74.service"
}

[ "$(uname -r)" = 7.4.0-fleur ] || stop_root runtime-version
stage_lte74 || echo 'MIEL74 LTE unavailable' >/dev/console
stage_tiny74 || echo 'MIEL74 TinySys unavailable' >/dev/console
stage_sd74 || echo 'MIEL74 microSD unavailable' >/dev/console
insmod /uhid.ko || echo 'MIEL74 UHID unavailable' >/dev/console
insmod /fuse.ko || echo 'MIEL74 FUSE unavailable' >/dev/console
