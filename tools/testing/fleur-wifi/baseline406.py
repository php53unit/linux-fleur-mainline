"""Фиксирует исходное состояние для интеграции WLAN на основании кадра v405."""
from pathlib import Path
import sys

from receive345 import valid

frame = Path(sys.argv[1]).read_bytes().strip()
if not frame.startswith(b"MIEL405 slot=B ") or not valid(frame):
    sys.exit("Нужен корректный аппаратный кадр MIEL405")
prefix, separator, load = frame.partition(b" load=")
if not separator:
    sys.exit("В кадре отсутствует результат загрузки MCU")
emi = dict(item.split(b"=", 1) for item in prefix.split()[1:])
mcu = dict(item.split(b"=", 1) for item in (b"load=" + load).split())
if (mcu.get(b"load"), mcu.get(b"emi")) != (b"ok", b"f") or not mcu.get(b"mcu", b"").startswith(b"00000000:00001d1e:"):
    sys.exit("Запуск MCU в v405 не подтверждён")
if (mcu.get(b"rst"), mcu.get(b"post")) != (b"1:1", b"00:12"):
    sys.exit("Возврат MCU и SPM в исходное состояние не подтверждён")
print("MCU подтвердил запуск, затем домен выключен")
for key in (b"r27", b"r18", b"r29", b"control31", b"lock", b"gps", b"dma"):
    print(key.decode(), emi[key].decode())
print("EMI: показания сняты до цикла питания. Владение и блокировка для WLAN не подтверждены.")
