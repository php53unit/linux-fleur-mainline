"""Запись нуля в байт адаптера при обработке событий HIF."""
from stock198 import check, wifi

# X28 содержит адрес поля +0x27668. Чтение [X28,#2] относится к другому байту.
check(wifi, "hif_thread",
      "@f9400298 @528ecd0b @72a0004b @8b0b031c @a90567fc @a94567fc "
      "@39400b88 @aa1803e0 wlanAcquirePowerControl @52800020 test_and_clear_bit "
      "@2a0003f3 @350000a0 @52800260 test_and_clear_bit @340003a0 "
      "@3900039f @394002e8 @37000088 kalIsResetting @72001c1f @54000120 "
      "@aa1803e0 wlanIST")
print("V199_HIF clear_offset=0x27668 events=1,19 before_halt=1")
