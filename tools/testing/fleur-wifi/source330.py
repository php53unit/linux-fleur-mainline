"""Сверяем положение строки в патчах и извлекаем штатный опрос MT6781."""
from hashlib import sha256
from pathlib import Path
import sys
import tarfile

path, stage = map(Path, sys.argv[1:])
if sha256(path.read_bytes()).hexdigest() != "772cfe5dcb5af6e9aaf56aa391784e08091de583d7bb3bd2e4bd57f8d787c248":
    raise SystemExit("archive mismatch")
root = "MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/connectivity/common/common_main/platform/"
with tarfile.open(path) as archive:
    hw = archive.extractfile(root + "mtk_wcn_consys_hw.c").read().decode()
    gen = archive.extractfile(root + "mt6781_pos_gen.c").read().decode()
pos = hw.index("consys_ic_hw_reset_bit_set(DISABLE)")
pos = hw.index("consys_ic_polling_goto_idle()", pos)
hw.index("consys_ic_wifi_ctrl_switch_conn_mode()", pos)
start = gen.index("int consys_polling_goto_idle_mt6781_gen(unsigned int *pconsys_ver_id)\n{")
Path("poll330.inc").write_text(gen[start:gen.index("\n}", start) + 2] + "\n")
for suffix, offset in (("2_1", 0x2d258), ("2a_1", 0x2d000)):
    body = (stage / f"soc2_2_ram_mcu_{suffix}_hdr.bin").read_bytes()[48:]
    if body.count(b"EMIFWLOG") != 1 or body.index(b"EMIFWLOG") != offset:
        raise SystemExit("MCU literal")
    for name in (f"soc2_2_ram_wifi_{suffix}_hdr.bin", f"WIFI_RAM_CODE_soc2_2_{suffix}.bin"):
        if b"EMIFWLOG" in (stage / name).read_bytes():
            raise SystemExit("WLAN literal")
    print(f"V330_SOURCE {suffix} mcu_literal={offset:#x} ready_slot=0x58038")
