#!/bin/bash
set -euo pipefail
if (( $# != 2 )); then
  echo "Использование: bash stage-fleur-cellular-ram.sh КАТАЛОГ_КОПИИ root@ТЕЛЕФОН" >&2
  exit 2
fi
backup=$1
target=$2
if [[ ! $target =~ ^root@[a-zA-Z0-9._-]+$ ]]; then
  echo "Укажите SSH-адрес root на телефоне" >&2
  exit 2
fi
here=$(cd -- "$(dirname -- "$0")" && pwd)
tmp=$(mktemp -d /dev/shm/fleur-stage.XXXXXX)
trap 'rm -rf -- "$tmp"' EXIT
/usr/bin/python3 -B "$here/stage-fleur-nvram.py" --backup "$backup" --output "$tmp"
ssh_options=(-o BatchMode=yes -o StrictHostKeyChecking=yes)
if [[ -n ${FLEUR_HOST_KEY_ALIAS:-} ]]; then
  ssh_options+=(-o "HostKeyAlias=$FLEUR_HOST_KEY_ALIAS")
fi
# Данные передаются потоком и распаковываются только в tmpfs телефона.
remote='set -eu
test "$(findmnt -n -o FSTYPE -T /run)" = tmpfs
test ! -e /run/fleur-md1
install -d -m 0700 /run/fleur-md1
trap '\''rm -rf -- /run/fleur-md1'\'' EXIT
tar -xpf - --no-same-owner -C /run/fleur-md1
/usr/bin/python3 -B /usr/local/lib/fleur-lte/fleur-cellular-start.py --verify
trap - EXIT'
tar -C "$tmp" -cf - fs files.json | ssh "${ssh_options[@]}" -- "$target" "$remote"
echo "Набор проверен в RAM телефона. Запуск доступен из шторки Phosh."
