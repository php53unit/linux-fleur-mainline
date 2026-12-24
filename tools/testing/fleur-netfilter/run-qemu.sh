#!/usr/bin/env bash
# Проверить iptables в изолированной машине QEMU.
set -euo pipefail
kernel=$(realpath -e "${1:?Укажите Image ARM64}")
armroot=$(realpath -e "${2:?Укажите корень извлечённых ARM64 iptables и библиотек}")
busybox=$(realpath -e "${3:?Укажите статический BusyBox ARM64}")
out=${4:?Укажите новый каталог проверки}
test ! -e "$out"
mkdir -p "$out/root"/{bin,lib,usr/lib,usr/sbin,etc,proc,sys,dev,run}
out=$(realpath "$out")
root="$out/root"
cp "$busybox" "$root/bin/busybox"
printf 'icmp 1 ICMP\ntcp 6 TCP\nudp 17 UDP\nipv6-icmp 58\n' > "$root/etc/protocols"
cp -a "$armroot/usr/lib/aarch64-linux-gnu" "$root/usr/lib/"
cp -a "$armroot/usr/lib/ld-linux-aarch64.so.1" "$root/usr/lib/"
ln -s /usr/lib/ld-linux-aarch64.so.1 "$root/lib/ld-linux-aarch64.so.1"
cp "$armroot/usr/sbin/xtables-nft-multi" "$armroot/usr/sbin/xtables-legacy-multi" "$root/usr/sbin/"
for name in iptables ip6tables iptables-nft ip6tables-nft; do
    ln -s xtables-nft-multi "$root/usr/sbin/$name"
done
for name in iptables-legacy ip6tables-legacy; do
    ln -s xtables-legacy-multi "$root/usr/sbin/$name"
done
cat > "$root/init" <<'INIT'
#!/bin/busybox sh
/bin/busybox mount -t proc proc /proc
/bin/busybox mount -t sysfs sysfs /sys
/bin/busybox mount -t devtmpfs devtmpfs /dev
export PATH=/usr/sbin:/bin
export LD_LIBRARY_PATH=/usr/lib/aarch64-linux-gnu
export XTABLES_LIBDIR=/usr/lib/aarch64-linux-gnu/xtables
finish() {
    status=$?
    if [ "$status" -eq 0 ]; then
        echo MIEL_NETFILTER_QEMU_OK
    else
        echo MIEL_NETFILTER_QEMU_FAILED
    fi
    /bin/busybox poweroff -f
}
trap finish EXIT
set -e
iptables -nvL
ip6tables -nvL
iptables-legacy -nvL
ip6tables-legacy -nvL
/bin/busybox ip link set lo up
iptables -A INPUT -p icmp -j ACCEPT
/bin/busybox ping -c 1 -W 3 127.0.0.1
iptables -nvxL INPUT | /bin/busybox awk '$3 == "ACCEPT" && $1+0 > 0 {ok=1} END {exit !ok}'
iptables -D INPUT -p icmp -j ACCEPT
iptables-nft -N MIEL_TEST
iptables-nft -A MIEL_TEST -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
iptables-nft -C MIEL_TEST -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
iptables-nft -F MIEL_TEST
iptables-nft -X MIEL_TEST
iptables-nft -t nat -A POSTROUTING -s 192.0.2.0/24 -j MASQUERADE
iptables-nft -t nat -C POSTROUTING -s 192.0.2.0/24 -j MASQUERADE
iptables-nft -t nat -D POSTROUTING -s 192.0.2.0/24 -j MASQUERADE
ip6tables-nft -N MIEL_TEST
ip6tables-nft -X MIEL_TEST
INIT
chmod +x "$root/init"
(cd "$root"; find . -print0 | cpio -o -0 -H newc --quiet | gzip) > "$out/initramfs.gz"
timeout 120 "${QEMU:-qemu-system-aarch64}" -machine virt -nic none -cpu cortex-a53 -m 768 \
    -nographic -no-reboot -kernel "$kernel" -initrd "$out/initramfs.gz" \
    -append 'console=ttyAMA0 rdinit=/init panic=-1' > "$out/qemu.log" 2>&1
grep MIEL_NETFILTER_QEMU_OK "$out/qemu.log"
