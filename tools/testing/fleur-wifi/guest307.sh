# Только временная сборка для virt. Сверяем обе части с локальным boot v65.
files="$archive/slot-b-v65-wifi-boot/files"
python3 - "$files" "$kit/tests/ram.sha256" <<'PY'
import gzip, hashlib, struct, subprocess, sys
from pathlib import Path

files = Path(sys.argv[1])
boot = (files / "boot-b-v65-wifi.img").read_bytes()
ram = (files / "miel-v65-wifi.cpio.gz").read_bytes()
ksize, _, rsize = struct.unpack_from("<III", boot, 8)
page, = struct.unpack_from("<I", boot, 36)
if boot[:8] != b"ANDROID!" or page != 2048 or ksize != 9044540:
    raise SystemExit("boot header")
offset = page + (ksize + page - 1) // page * page
if boot[offset:offset+rsize] != ram or hashlib.sha256(ram).hexdigest() != "e82cae085c306d74c6816e6138e0eb289508db68b1937309bdd69309917a02d9":
    raise SystemExit("v65 ramdisk")
kernel = gzip.decompress(boot[page:page+ksize])
if hashlib.sha256(kernel).hexdigest() != "a75ecae8e20fb8574f391d224acdb18764467f69015bc80f69444aab5aec21ca":
    raise SystemExit("v65 kernel")
entries = subprocess.check_output(["cpio", "--quiet", "-it"], input=gzip.decompress(ram))
names = {Path(x).name for x in entries.decode().splitlines()}
required = {x.split()[1] for x in Path(sys.argv[2]).read_text().splitlines()}
if len(required) != 14 or required & names or "miel-wmt-memory.ko" not in names:
    raise SystemExit("unexpected v65 inventory")
Path("Image307").write_bytes(kernel)
Path("ram307.gz").write_bytes(ram)
PY
sed -i 's|"$v18/files/Image"|"$root/Image307"|;s|"$v18/files/miel-v18-wifi.cpio.gz"|"$root/ram307.gz"|' run-vm.sh
grep -q 'kernel "$root/Image307"' run-vm.sh
grep -q 'cat "$root/ram307.gz" extra.gz' run-vm.sh
