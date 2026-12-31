import hashlib
import sys
import tarfile

root = "MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/connectivity/wlan/core/gen4m/"
with tarfile.open(sys.argv[1]) as archive:
    def lines(path, digest):
        data = archive.extractfile(root + path).read()
        if hashlib.sha256(data).hexdigest() != digest:
            raise SystemExit(path)
        return data.decode().splitlines()

    nic = lines("nic/nic.c", "4e151a1efa62b157e46e52ed255c5bbe884d8a08bc4e990ea2d72a1a24cb128b")
    wlan = lines("common/wlan_lib.c", "efd6a54267554f75b0728f0b068a403c754640fb91035613efe0480b3da00432")
    fw = lines("chips/common/fw_dl.c", "9cd8bbe04c3911ad376ac4a5e9ae8cffede50c7edff1f2a2b678d60b1be8234e")

# Один поток в госте. Из критической секции берём только изменение номера.
print("static void reset134(struct adapter134 *prAdapter) {", wlan[767], "}")
print("static u8 next134(struct adapter134 *prAdapter) { u8 ucRetval;")
print(*nic[996:998], nic[1001], "}")
# Заголовок и статус уже разобраны. Пропускаем журналирование и диагностику ошибки.
print("static bool accept134(struct event134 *prInitEvent, u8 ucCmdSeqNum) {")
print("struct event134 *prEventCmdResult = prInitEvent; bool u4Status;")
print("\n".join(fw[1503:1508] + fw[1513:1514] + fw[1524:1529]))
print("return u4Status; }")
