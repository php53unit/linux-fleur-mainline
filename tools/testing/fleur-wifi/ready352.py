"""Локальная проверка образов из PINS без доступа к устройству."""
import argparse
import gzip
import hashlib
from pathlib import Path
import subprocess

from boot352 import entries, unpack

PIN = "acfd95ba64c2b8e11c39710424e21d302e78550ad6a95e03a4d2f8cf0d9cb2f6"


PINS = {351: PIN, 367: "5412063b51f497f7893ddf53cde19be1b7caf52ac2044e23b42cc1b5f4f1c48d",
        373: "8ecdeab7545147a54e9ff94879c2b716bcc5fc9b84a220f2a055b2b5df83ab6e",
        375: "ebe946d2464881d04760ff5f9b7888662786db3cedc400413affe0eaf2dcf414",
        377: "692c0cc567f0043dec1ae789b5ffc9792f5b4881eccc9d2de93cf824e5fe6ea0",
        378: "5db9a501fe4a16cbe7e27891eff25fe5b4db661aab6b207f659f599cfc906878",
        381: "ed6e46338c7c56e6a820b7b236a97b00e8b407ec4e3df2f5e3ad39bef0b6b3ce",
        383: "4bc658ef48b598be7d08d761ced012cdcef134b831a0838fe8df27c0457b313b",
        384: "93723e8eecde243c8ee9dc894f498501765b0d3a902792159cf44795ea86f2bc",
        385: "195a96efd7abef48fc11f1602815beb12d6bc9bd95d626fbf1874778d5b033f0",
        386: "0a8b4b116f9ec216ed28a8bb8cd736a01f96b07dca4ca40a0f20ffe05a0e16f1",
        387: "d1c3c43bdeaabe92dc135034185b76c8481fae232766c871df22ee3df51a4e7a",
        388: "76e554090ce3efd8b90d18c9a5e7089a8496186f2b2d70bd8474221c63178ae1",
        389: "261053a5efc2169e89426e9511b1721114c4616965f45a475e2a0a37dbfe4b9f",
        390: "cd0d0ebecd26437d7b8d74858157576e0bb6b249b90902399bba7670c91eda52",
        391: "fd173e8ded257155ed18077c121310008428d82b57323d077c3e7dad37984ecc",
        392: "1996bb2ec08ac618ab12a9442b33a9241bc2b51570f05905d8c3072fb89cdb5e",
        393: "b9c7f8a8c34434861466491cf9537777ceb03bb3952932ffbcda006ca52b8eba",
        394: "264103849f2fde219dedee314c89f30137100f125551bbaba6d8c83820dc72d7",
        395: "1ff741425659257339555c07cbb942ff7ac9734d98813314f3853593fbb50af7",
        396: "caa0c31e70fe3b7f28e4c4b9224fc53b687870534b9e65e05b312e1f0b8d6f78",
        397: "e9652120beaf40ffda596b0d50d57d03f5f8f57bff5cb66d3f36b740f161b48a",
        398: "0f349172d8175a0b1cad408d2d71291b7314a7045b2fa2526277342d4729b2ab",
        399: "4d0e8de86030f9e3f8c7479bcc9bbbd40cdbc38a87945cd2048d199385b86d6b",
        400: "90a6b86bc93871e09505555dab8117fd48b6bf8ca2d057a464fdb564f625b521",
        401: "a34702b24ccb8440d011c15b2fbdb6f2793bd17b83ffe595f82e6e56730e5037",
        402: "9ff83c88f8bc009ada5d187db9bdc4de6d0c280d14ac077b579f776a3e1b9529",
        403: "a7fdb5409c4d2726d114c43e7f8b11f61a15471dd7b8ba697b60c9e0d24885b7",
        404: "1bf27bc2df529a188f582319addb793b4b76711cec1c66f5945cdb1531dfbdeb",
        405: "c82d376d4d78ecd861d6bb84825e23a0969e37d57243b3c607941102fd395bd5",
        406: "fc005029e2cfd8f9289da983488d80b2dc5b614ae3b4bbce34888891095e74a7",
        407: "4c9dcfdcc44a91d08c06e242ba0c11de86062f94d8763239fa6d8db33cb0972e",
        408: "9a0decb6184b69ddc1ae9b08b17a62b51c2b62c6ce6157e1701ce017f74fd9da",
        409: "bfa36e28d9bcd82ef34db597d3602852054dce2329b28bd3543bb445de2882fb",
        410: "49e68bd60995335dd65a11d5f429fecff6af746f67cb0292b12c33632db32895"}


def verify(image, base, version=351):
    if hashlib.sha256(image).hexdigest() != PINS.get(version):
        raise ValueError(f"Не совпадает SHA-256 проверяемого образа v{version}")
    kernel, ram, dt = unpack(image)
    old_kernel, _, old_dt = unpack(base)
    cmd = base[64:576]
    if version in (373, 375, 377, 378, 381, 383, 384, 385, 386, 387, 388, 389, 390, 391, 392, 393, 394, 395, 396, 397, 398, 399, 400, 401, 402, 403, 404, 405, 406, 407, 408, 409, 410):
        # В v373 допустима только замена тайм-аута в обоих источниках.
        cmd = cmd.replace(b" panic=0 ", b" panic=5 ")
        old_dt = old_dt.replace(b" panic=0 ", b" panic=5 ")
    kernel_ok = kernel == old_kernel
    if version in (375, 377, 378, 381, 383, 384, 385, 386, 387, 388, 389, 390, 391, 392, 393, 394, 395, 396, 397, 398, 399, 400, 401, 402, 403, 404, 405, 406, 407, 408, 409, 410):
        kernel_ok = hashlib.sha256(kernel).hexdigest() == (
            "4f9b584026481fc0a267dc14545391b0eb024d599e493fa8232ee93a212e0c0b")
    if not kernel_ok or dt != old_dt or image[64:576] != cmd:
        raise ValueError("Изменены ядро, DTB или параметры загрузки")
    files, _ = entries(gzip.decompress(ram))
    if version in (373, 375, 377, 378, 381, 383, 384, 385, 386, 387, 388, 389, 390, 391, 392, 393, 394, 395, 396, 397, 398, 399, 400, 401, 402, 403, 404, 405, 406, 407, 408, 409, 410):
        init = files["init"][1]
        wifi_ssh = version == 410 and b"/root/authorized_keys410" in files.get(
            "net410", (None, b""))[1]
        timer = (b"/bin/busybox sleep 90" in init, b"/bin/busybox reboot -nf" in init)
        if wifi_ssh:
            if any(timer):
                raise ValueError("Лишняя перезагрузка в образе SSH")
        elif not all(timer):
            raise ValueError("Нет лимита диагностики")
    if version in (367, 373, 375, 377, 378, 381, 383, 384, 385, 386, 387, 388, 389, 390, 391, 392, 393, 394, 395, 396, 397, 398, 399, 400, 401, 402, 403, 404, 405, 406, 407, 408, 409, 410):
        # Формат отчёта общий, поэтому версию определяем до подключения USB.
        rule = files["check-memory"][1]
        if not all(x in rule for x in (b"mblock-*-SCP-reserved", b"000000009fc000000000000000300000",
                                       b'no-map"', b'reusable"', b"/memory-layout")):
            raise ValueError("Нет строгой проверки SCP")
    for name in ("init", "diag344", "report345", "usb-diag", "check-memory"):
        if not files[name][0][1] & 0o100:
            raise ValueError(name)
        subprocess.run(["dash", "-n"], input=files[name][1], check=True)
    for name in ("init", "diag344", "report345"):
        if b"androidboot.slot_suffix=_b" not in files[name][1] or b"n==1" not in files[name][1]:
            raise ValueError(name)
    for name in ("miel-observe351.ko", "miel-wmt-memory.ko", "once344"):
        if files[name][1][:4] != b"\x7fELF":
            raise ValueError(name)
    if any(n.startswith(("guest", "model", "miel-gps", "miel-preflight")) for n in files):
        raise ValueError("Посторонний модуль")
    if version == 383:
        for name in ("miel-consys-preflight.ko", "miel-spm-diag.ko", "passive383.ko"):
            if files[name][1][:4] != b"\x7fELF":
                raise ValueError(name)
        if "passive381.ko" in files or b"passive383" not in files["init"][1] or \
                b"MIEL383 " not in files["report345"][1]:
            raise ValueError("v383 profile")
    if version == 384:
        if files["conn384.ko"][1][:4] != b"\x7fELF":
            raise ValueError("conn384.ko")
        if any(name in files for name in ("passive381.ko", "passive383.ko",
                                           "miel-consys-preflight.ko", "miel-spm-diag.ko")):
            raise ValueError("v384 old module")
        if b"conn384" not in files["init"][1] or b"MIEL384 " not in files["report345"][1]:
            raise ValueError("v384 profile")
    if version == 385:
        if files["conn385.ko"][1][:4] != b"\x7fELF":
            raise ValueError("conn385.ko")
        if "conn384.ko" in files:
            raise ValueError("v385 old module")
        if b"conn385" not in files["init"][1] or b"MIEL385 " not in files["report345"][1]:
            raise ValueError("v385 profile")
    if version == 386:
        if files["conn386.ko"][1][:4] != b"\x7fELF":
            raise ValueError("conn386.ko")
        if "conn385.ko" in files:
            raise ValueError("v386 old module")
        if b"conn386" not in files["init"][1] or b"MIEL386 " not in files["report345"][1]:
            raise ValueError("v386 profile")
    if version == 387:
        if files["conn387.ko"][1][:4] != b"\x7fELF":
            raise ValueError("conn387.ko")
        if "conn386.ko" in files:
            raise ValueError("v387 old module")
        if b"conn387" not in files["init"][1] or b"MIEL387 " not in files["report345"][1]:
            raise ValueError("v387 profile")
    if version == 388:
        if files["conn388.ko"][1][:4] != b"\x7fELF":
            raise ValueError("conn388.ko")
        if "conn387.ko" in files:
            raise ValueError("v388 old module")
        if b"conn388" not in files["init"][1] or b"MIEL388 " not in files["report345"][1]:
            raise ValueError("v388 profile")
    if version == 389:
        if files["conn389.ko"][1][:4] != b"\x7fELF":
            raise ValueError("conn389.ko")
        if "conn388.ko" in files:
            raise ValueError("v389 old module")
        if b"conn389" not in files["init"][1] or b"MIEL389 " not in files["report345"][1]:
            raise ValueError("v389 profile")
    if version == 390:
        if files["vcn390.ko"][1][:4] != b"\x7fELF":
            raise ValueError("vcn390.ko")
        if "conn389.ko" in files:
            raise ValueError("v390 old module")
        if b"vcn390" not in files["init"][1] or b"MIEL390 " not in files["report345"][1]:
            raise ValueError("v390 profile")
    if version == 391:
        for name in ("vcn390.ko", "prov391.ko", "miel-consys-preflight.ko",
                     "miel-spm-diag.ko", "sspm391.ko", "miel-wifi-resources.ko"):
            if files[name][1][:4] != b"\x7fELF":
                raise ValueError(name)
        if "conn389.ko" in files:
            raise ValueError("v391 old module")
        init = files["init"][1]
        if not all(x in init for x in (b"insmod /vcn390.ko", b"insmod /prov391.ko",
                                       b"insmod /miel-consys-preflight.ko",
                                       b"insmod /miel-spm-diag.ko",
                                       b"insmod /sspm391.ko",
                                       b"insmod /miel-wifi-resources.ko")):
            raise ValueError("v391 init")
        if b"MIEL391 " not in files["report345"][1]:
            raise ValueError("v391 profile")
    if version in (392, 393, 394, 395, 396, 397, 398, 399, 400, 401, 402, 403, 404, 405, 406, 407, 408, 409, 410):
        for name in ("vcn390.ko", "prov391.ko", "miel-consys-preflight.ko",
                     "miel-spm-diag.ko", "miel-sspm-link.ko", "miel-sspm-ctrl.ko",
                     "miel-wifi-resources.ko"):
            if files[name][1][:4] != b"\x7fELF":
                raise ValueError(name)
        if "sspm391.ko" in files or "conn389.ko" in files:
            raise ValueError(f"v{version} old module")
        init = files["init"][1]
        if not all(x in init for x in (b"insmod /vcn390.ko", b"insmod /prov391.ko",
                                       b"insmod /miel-consys-preflight.ko",
                                       b"insmod /miel-spm-diag.ko",
                                       b"insmod /miel-sspm-link.ko",
                                       b"insmod /miel-sspm-ctrl.ko",
                                       b"insmod /miel-wifi-resources.ko")):
            raise ValueError(f"v{version} init")
        if init.index(b"insmod /miel-sspm-ctrl.ko") < init.index(b"insmod /miel-freq.ko"):
            raise ValueError(f"v{version} order")
        if version == 392:
            if b"MIEL392 " not in files["report345"][1]:
                raise ValueError("v392 profile")
        elif version == 393:
            if files["pulse393.ko"][1][:4] != b"\x7fELF":
                raise ValueError("pulse393.ko")
            if b"miel_pwrap_vcn393_switch" not in files["miel-pwrap.ko"][1]:
                raise ValueError("v393 miel-pwrap")
            if b"insmod /pulse393.ko" not in init or \
                    init.index(b"insmod /pulse393.ko") < init.index(b"insmod /prov391.ko"):
                raise ValueError("v393 pulse init")
            report = files["report345"][1]
            if b"MIEL393 " not in report or \
                    b"/sys/module/pulse393/parameters/state" not in report:
                raise ValueError("v393 profile")
        elif version == 394:
            if "pulse393.ko" in files or b"insmod /pulse393.ko" in init:
                raise ValueError("v394 old pulse module")
            if files["conn394.ko"][1][:4] != b"\x7fELF":
                raise ValueError("conn394.ko")
            if b"miel_pwrap_vcn393_switch" not in files["miel-pwrap.ko"][1]:
                raise ValueError("v394 miel-pwrap")
            if b"insmod /conn394.ko" not in init or \
                    init.index(b"insmod /conn394.ko") < init.index(b"insmod /prov391.ko"):
                raise ValueError("v394 conn init")
            report = files["report345"][1]
            if b"MIEL394 " not in report or \
                    b"/sys/module/conn394/parameters/state" not in report:
                raise ValueError("v394 profile")
        elif version == 395:
            if "pulse393.ko" in files or b"insmod /pulse393.ko" in init or \
                    "conn394.ko" in files or b"insmod /conn394.ko" in init:
                raise ValueError("v395 old module")
            if files["conn395.ko"][1][:4] != b"\x7fELF":
                raise ValueError("conn395.ko")
            if b"miel_pwrap_vcn393_switch" not in files["miel-pwrap.ko"][1]:
                raise ValueError("v395 miel-pwrap")
            if b"insmod /conn395.ko" not in init or \
                    init.index(b"insmod /conn395.ko") < init.index(b"insmod /prov391.ko"):
                raise ValueError("v395 conn init")
            report = files["report345"][1]
            if b"MIEL395 " not in report or \
                    b"/sys/module/conn395/parameters/state" not in report:
                raise ValueError("v395 profile")
        elif version == 396:
            if "pulse393.ko" in files or b"insmod /pulse393.ko" in init or \
                    "conn394.ko" in files or b"insmod /conn394.ko" in init or \
                    "conn395.ko" in files or b"insmod /conn395.ko" in init:
                raise ValueError("v396 old module")
            if files["conn396.ko"][1][:4] != b"\x7fELF":
                raise ValueError("conn396.ko")
            if b"miel_pwrap_vcn393_switch" not in files["miel-pwrap.ko"][1]:
                raise ValueError("v396 miel-pwrap")
            if b"insmod /conn396.ko" not in init or \
                    init.index(b"insmod /conn396.ko") < init.index(b"insmod /prov391.ko"):
                raise ValueError("v396 conn init")
            report = files["report345"][1]
            if b"MIEL396 " not in report or \
                    b"/sys/module/conn396/parameters/state" not in report:
                raise ValueError("v396 profile")
        elif version == 397:
            if "pulse393.ko" in files or b"insmod /pulse393.ko" in init or \
                    "conn394.ko" in files or b"insmod /conn394.ko" in init or \
                    "conn395.ko" in files or b"insmod /conn395.ko" in init or \
                    "conn396.ko" in files or b"insmod /conn396.ko" in init:
                raise ValueError("v397 old module")
            if files["conn397.ko"][1][:4] != b"\x7fELF":
                raise ValueError("conn397.ko")
            if b"miel_pwrap_vcn393_switch" not in files["miel-pwrap.ko"][1]:
                raise ValueError("v397 miel-pwrap")
            if b"insmod /conn397.ko" not in init or \
                    init.index(b"insmod /conn397.ko") < init.index(b"insmod /prov391.ko"):
                raise ValueError("v397 conn init")
            report = files["report345"][1]
            if b"MIEL397 " not in report or \
                    b"/sys/module/conn397/parameters/state" not in report:
                raise ValueError("v397 profile")
        elif version == 398:
            if "pulse393.ko" in files or b"insmod /pulse393.ko" in init or \
                    "conn394.ko" in files or b"insmod /conn394.ko" in init or \
                    "conn395.ko" in files or b"insmod /conn395.ko" in init or \
                    "conn396.ko" in files or b"insmod /conn396.ko" in init or \
                    "conn397.ko" in files or b"insmod /conn397.ko" in init:
                raise ValueError("v398 old module")
            if files["conn398.ko"][1][:4] != b"\x7fELF":
                raise ValueError("conn398.ko")
            if b"miel_pwrap_vcn393_switch" not in files["miel-pwrap.ko"][1]:
                raise ValueError("v398 miel-pwrap")
            if b"insmod /conn398.ko" not in init or \
                    init.index(b"insmod /conn398.ko") < init.index(b"insmod /prov391.ko"):
                raise ValueError("v398 conn init")
            report = files["report345"][1]
            if b"MIEL398 " not in report or \
                    b"/sys/module/conn398/parameters/state" not in report:
                raise ValueError("v398 profile")
        elif version == 399:
            if "pulse393.ko" in files or b"insmod /pulse393.ko" in init or \
                    "conn394.ko" in files or b"insmod /conn394.ko" in init or \
                    "conn395.ko" in files or b"insmod /conn395.ko" in init or \
                    "conn396.ko" in files or b"insmod /conn396.ko" in init or \
                    "conn397.ko" in files or b"insmod /conn397.ko" in init or \
                    "conn398.ko" in files or b"insmod /conn398.ko" in init:
                raise ValueError("v399 old module")
            if files["conn399.ko"][1][:4] != b"\x7fELF":
                raise ValueError("conn399.ko")
            if b"miel_pwrap_vcn393_switch" not in files["miel-pwrap.ko"][1]:
                raise ValueError("v399 miel-pwrap")
            if b"insmod /conn399.ko" not in init or \
                    init.index(b"insmod /conn399.ko") < init.index(b"insmod /prov391.ko"):
                raise ValueError("v399 conn init")
            report = files["report345"][1]
            if b"MIEL399 " not in report or \
                    b"/sys/module/conn399/parameters/state" not in report:
                raise ValueError("v399 profile")
        elif version == 400:
            if "pulse393.ko" in files or b"insmod /pulse393.ko" in init or \
                    "conn394.ko" in files or b"insmod /conn394.ko" in init or \
                    "conn395.ko" in files or b"insmod /conn395.ko" in init or \
                    "conn396.ko" in files or b"insmod /conn396.ko" in init or \
                    "conn397.ko" in files or b"insmod /conn397.ko" in init or \
                    "conn398.ko" in files or b"insmod /conn398.ko" in init or \
                    "conn399.ko" in files or b"insmod /conn399.ko" in init:
                raise ValueError("v400 old module")
            if files["conn400.ko"][1][:4] != b"\x7fELF":
                raise ValueError("conn400.ko")
            if b"miel_pwrap_vcn393_switch" not in files["miel-pwrap.ko"][1]:
                raise ValueError("v400 miel-pwrap")
            if b"insmod /conn400.ko" not in init or \
                    init.index(b"insmod /conn400.ko") < init.index(b"insmod /prov391.ko"):
                raise ValueError("v400 conn init")
            report = files["report345"][1]
            if b"MIEL400 " not in report or \
                    b"/sys/module/conn400/parameters/state" not in report:
                raise ValueError("v400 profile")
        elif version == 401:
            if "pulse393.ko" in files or b"insmod /pulse393.ko" in init or \
                    "conn394.ko" in files or b"insmod /conn394.ko" in init or \
                    "conn395.ko" in files or b"insmod /conn395.ko" in init or \
                    "conn396.ko" in files or b"insmod /conn396.ko" in init or \
                    "conn397.ko" in files or b"insmod /conn397.ko" in init or \
                    "conn398.ko" in files or b"insmod /conn398.ko" in init or \
                    "conn399.ko" in files or b"insmod /conn399.ko" in init or \
                    "conn400.ko" in files or b"insmod /conn400.ko" in init:
                raise ValueError("v401 old module")
            if files["conn401.ko"][1][:4] != b"\x7fELF":
                raise ValueError("conn401.ko")
            if b"miel_pwrap_vcn33_switch" not in files["miel-pwrap.ko"][1] or \
                    b"miel_pwrap_vcn28_switch" not in files["miel-pwrap.ko"][1] or \
                    b"miel_pwrap_vcn393_switch" not in files["miel-pwrap.ko"][1]:
                raise ValueError("v401 miel-pwrap")
            if b"insmod /conn401.ko" not in init or \
                    init.index(b"insmod /conn401.ko") < init.index(b"insmod /prov391.ko"):
                raise ValueError("v401 conn init")
            report = files["report345"][1]
            if b"MIEL401 " not in report or \
                    b"/sys/module/conn401/parameters/state" not in report:
                raise ValueError("v401 profile")
        elif version == 402:
            if "pulse393.ko" in files or b"insmod /pulse393.ko" in init or \
                    "conn394.ko" in files or b"insmod /conn394.ko" in init or \
                    "conn395.ko" in files or b"insmod /conn395.ko" in init or \
                    "conn396.ko" in files or b"insmod /conn396.ko" in init or \
                    "conn397.ko" in files or b"insmod /conn397.ko" in init or \
                    "conn398.ko" in files or b"insmod /conn398.ko" in init or \
                    "conn399.ko" in files or b"insmod /conn399.ko" in init or \
                    "conn400.ko" in files or b"insmod /conn400.ko" in init or \
                    "conn401.ko" in files or b"insmod /conn401.ko" in init:
                raise ValueError("v402 old module")
            if files["conn402.ko"][1][:4] != b"\x7fELF":
                raise ValueError("conn402.ko")
            if b"miel_pwrap_vcn33_switch" not in files["miel-pwrap.ko"][1] or \
                    b"miel_pwrap_vcn28_switch" not in files["miel-pwrap.ko"][1] or \
                    b"miel_pwrap_vcn393_switch" not in files["miel-pwrap.ko"][1] or \
                    b"miel_pwrap_rails401_profile" not in files["miel-pwrap.ko"][1]:
                raise ValueError("v402 miel-pwrap")
            fw_expect = {
                "lib/firmware/soc2_2_ram_mcu_2_1_hdr.bin":
                    (198764, "ceb461dfc412e1b31d9c64186ee70c1d3ff5c8f5eac6b5fc1d112a607092064b"),
                "lib/firmware/soc2_2_ram_wifi_2_1_hdr.bin":
                    (243344, "bc642136fd0a9c6ded0653225955cb3485821ff9014f029db859882e7f1e5819"),
                "lib/firmware/WIFI_RAM_CODE_soc2_2_2_1.bin":
                    (691064, "6a8e9b2f8d52f04d71a0e0afe26ea0055d99a0aea64022ec76c01e1e9e52de3a"),
            }
            for name, (size, digest) in fw_expect.items():
                if name not in files:
                    raise ValueError("v402 firmware")
                if len(files[name][1]) != size or \
                        hashlib.sha256(files[name][1]).hexdigest() != digest:
                    raise ValueError("v402 firmware hash")
            if b"insmod /conn402.ko" not in init or \
                    init.index(b"insmod /conn402.ko") < init.index(b"insmod /prov391.ko"):
                raise ValueError("v402 conn init")
            report = files["report345"][1]
            if b"MIEL402 " not in report or \
                    b"/sys/module/conn402/parameters/state" not in report:
                raise ValueError("v402 profile")
        elif version == 403:
            if "pulse393.ko" in files or b"insmod /pulse393.ko" in init or \
                    "conn394.ko" in files or b"insmod /conn394.ko" in init or \
                    "conn395.ko" in files or b"insmod /conn395.ko" in init or \
                    "conn396.ko" in files or b"insmod /conn396.ko" in init or \
                    "conn397.ko" in files or b"insmod /conn397.ko" in init or \
                    "conn398.ko" in files or b"insmod /conn398.ko" in init or \
                    "conn399.ko" in files or b"insmod /conn399.ko" in init or \
                    "conn400.ko" in files or b"insmod /conn400.ko" in init or \
                    "conn401.ko" in files or b"insmod /conn401.ko" in init or \
                    "conn402.ko" in files or b"insmod /conn402.ko" in init:
                raise ValueError("v403 old module")
            if files["conn403.ko"][1][:4] != b"\x7fELF":
                raise ValueError("conn403.ko")
            if b"miel_pwrap_vcn33_switch" not in files["miel-pwrap.ko"][1] or \
                    b"miel_pwrap_vcn28_switch" not in files["miel-pwrap.ko"][1] or \
                    b"miel_pwrap_vcn393_switch" not in files["miel-pwrap.ko"][1] or \
                    b"miel_pwrap_rails401_profile" not in files["miel-pwrap.ko"][1]:
                raise ValueError("v403 miel-pwrap")
            fw_expect = {
                "lib/firmware/soc2_2_ram_mcu_2_1_hdr.bin":
                    (198764, "ceb461dfc412e1b31d9c64186ee70c1d3ff5c8f5eac6b5fc1d112a607092064b"),
                "lib/firmware/soc2_2_ram_wifi_2_1_hdr.bin":
                    (243344, "bc642136fd0a9c6ded0653225955cb3485821ff9014f029db859882e7f1e5819"),
                "lib/firmware/WIFI_RAM_CODE_soc2_2_2_1.bin":
                    (691064, "6a8e9b2f8d52f04d71a0e0afe26ea0055d99a0aea64022ec76c01e1e9e52de3a"),
            }
            for name, (size, digest) in fw_expect.items():
                if name not in files:
                    raise ValueError("v403 firmware")
                if len(files[name][1]) != size or \
                        hashlib.sha256(files[name][1]).hexdigest() != digest:
                    raise ValueError("v403 firmware hash")
            if b"insmod /conn403.ko" not in init or \
                    init.index(b"insmod /conn403.ko") < init.index(b"insmod /prov391.ko"):
                raise ValueError("v403 conn init")
            report = files["report345"][1]
            if b"MIEL403 " not in report or \
                    b"/sys/module/conn403/parameters/state" not in report:
                raise ValueError("v403 profile")
        else:
            if "pulse393.ko" in files or b"insmod /pulse393.ko" in init or \
                    "conn394.ko" in files or b"insmod /conn394.ko" in init or \
                    "conn395.ko" in files or b"insmod /conn395.ko" in init or \
                    "conn396.ko" in files or b"insmod /conn396.ko" in init or \
                    "conn397.ko" in files or b"insmod /conn397.ko" in init or \
                    "conn398.ko" in files or b"insmod /conn398.ko" in init or \
                    "conn399.ko" in files or b"insmod /conn399.ko" in init or \
                    "conn400.ko" in files or b"insmod /conn400.ko" in init or \
                    "conn401.ko" in files or b"insmod /conn401.ko" in init or \
                    "conn402.ko" in files or b"insmod /conn402.ko" in init or \
                    "conn403.ko" in files or b"insmod /conn403.ko" in init:
                raise ValueError("v404 old module")
            conn_version = min(version, 405)
            if files[f"conn{conn_version}.ko"][1][:4] != b"\x7fELF":
                raise ValueError(f"conn{version}.ko")
            if b"miel_pwrap_vcn33_switch" not in files["miel-pwrap.ko"][1] or \
                    b"miel_pwrap_vcn28_switch" not in files["miel-pwrap.ko"][1] or \
                    b"miel_pwrap_vcn393_switch" not in files["miel-pwrap.ko"][1] or \
                    b"miel_pwrap_rails401_profile" not in files["miel-pwrap.ko"][1]:
                raise ValueError("v404 miel-pwrap")
            fw_expect = {
                "lib/firmware/soc2_2_ram_mcu_2_1_hdr.bin":
                    (198764, "ceb461dfc412e1b31d9c64186ee70c1d3ff5c8f5eac6b5fc1d112a607092064b"),
                "lib/firmware/soc2_2_ram_wifi_2_1_hdr.bin":
                    (243344, "bc642136fd0a9c6ded0653225955cb3485821ff9014f029db859882e7f1e5819"),
                "lib/firmware/WIFI_RAM_CODE_soc2_2_2_1.bin":
                    (691064, "6a8e9b2f8d52f04d71a0e0afe26ea0055d99a0aea64022ec76c01e1e9e52de3a"),
            }
            for name, (size, digest) in fw_expect.items():
                if name not in files:
                    raise ValueError("v404 firmware")
                if len(files[name][1]) != size or \
                        hashlib.sha256(files[name][1]).hexdigest() != digest:
                    raise ValueError("v404 firmware hash")
            launch = b"/start407" if version in (407, 408, 409, 410) else f"insmod /conn{conn_version}.ko".encode()
            if init.count(launch) != 1 or init.index(launch) < init.index(b"insmod /prov391.ko"):
                raise ValueError("v404 conn init")
            if version in (407, 408, 409, 410):
                start = files["start407"][1]
                subprocess.run(["dash", "-n"], input=start, check=True)
                if not files["start407"][0][1] & 0o100 or b"n==1" not in start or \
                        b"androidboot.slot_suffix=_b" not in start or b"iw dev wlan0 scan passive" not in start:
                    raise ValueError("v407 startup")
                for module in ("miel-emi", "miel-diag", "btif", "wmt_build_in_adapter",
                               "wmt_drv", "wmt_chrdev_wifi", "wlan_drv_gen4m", "conn405"):
                    if module.encode() not in start or not files[module + ".ko"][1].startswith(b"\x7fELF"):
                        raise ValueError(module)
                if any(name in files for name in ("vm-pmic.ko", "refuse407.ko", "guest407")) or \
                        b"MIEL407 MODEL" in files["wlan_drv_gen4m.ko"][1] or \
                        b"fault407" in files["miel-emi.ko"][1] or b"scenario" in files["conn405.ko"][1]:
                    raise ValueError("v407 model")
                if version >= 408:
                    for module, marker in (("miel-emi", b"smc408"), ("wmt_drv", b"miel_wmt_accept408"),
                                           ("wlan_drv_gen4m", b"miel_wmt_wifi408"), ("conn405", b"miel_wmt_accept408")):
                        if marker not in files[module + ".ko"][1]:
                            raise ValueError(f"v408 {module}")
                    if b" smc408=" not in files["report345"][1]:
                        raise ValueError("v408 report")
                if version >= 409:
                    driver = files["wlan_drv_gen4m.ko"][1]
                    if not all(k in driver for k in (b"probe409", b"startseq", b"startstatus", b"miel_copied409",
                                                     b"txpending", b"startpoll", b"rxdesc")) or \
                            b"fail409" in driver or \
                            b" probe409=" not in files["report345"][1]:
                        raise ValueError("v409 probe")
                if version == 410:
                    bt = files["lib/firmware/soc2_2_ram_bt_2_1_hdr.bin"][1]
                    if hashlib.sha256(bt).hexdigest() != "089e40cdc7fcb78408f056976b3179e9b617640575faa175014dc2eb93be7b6f":
                        raise ValueError("v410 BT firmware")
                    conn = files["conn405.ko"][1]
                    if b"fault410" in conn or b"miel-btif410" not in conn or \
                            not all(key in conn and b" " + key + b"=" in files["report345"][1]
                                    for key in (b"stp410", b"cal410")):
                        raise ValueError("v410 BTIF")
            report = files["report345"][1]
            if f"MIEL{version} ".encode() not in report or \
                    f"/sys/module/conn{conn_version}/parameters/state".encode() not in report:
                raise ValueError("v404 profile")
    usb = files["usb-diag"][1]
    if not all(v in usb for v in (b"Miel v351 ACM", b"/run/frame345", b"/dev/ttyGS0")):
        raise ValueError("USB ACM")
    if "sd-handoff410" in files:
        if version != 410 or "sd-wifi410" not in files or \
                b"exec /sd-handoff410" not in files["init"][1]:
            raise ValueError("Профиль SD")
        for name in ("sd-handoff410", "sd-wifi410"):
            subprocess.run(["dash", "-n"], input=files[name][1], check=True)
    if any(v in usb + files["init"][1] for v in (b"/ssh-up", b"/handoff", b"/sd-root", b"ecm.usb0")):
        raise ValueError("Нарушен профиль RAM")
    return gzip.decompress(kernel), ram


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("base", type=Path)
    parser.add_argument("--image-version", type=int, choices=PINS, default=351)
    args = parser.parse_args()
    image = args.image.read_bytes()
    kernel, ram = verify(image, args.base.read_bytes(), args.image_version)
    Path("Image344").write_bytes(kernel)
    Path("ram344.gz").write_bytes(ram)
    print(f"V352_IMAGE_OK bytes={len(image)} sha256={PINS[args.image_version]}")
