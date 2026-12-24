"""Проверка маски ожидания и ветви одиночного запроса FW OWN."""
from stock173 import check, wifi

# w26 = 0x000fb003. Условие перепроверяется после регистрации в очереди.
check(wifi, "hif_thread", "@5296007a @72a001fa @1400000d wlanReleasePowerControl "
      "@394002e8 @37006c88 kalIsResetting @54006c21 @f94002e8 @8a1a0109 "
      "@ea1a011f @54000321 init_wait_entry prepare_to_wait_event @f94002e8 "
      "@ea1a011f @54000181 schedule prepare_to_wait_event @f94002e8 @ea1a011f "
      "@54000061 finish_wait @39400b88 @34000248 @f94002e8 @f140211f @540001e1 "
      "@528001e0 clear_bit @17ffffbe wlanAcquirePowerControl test_and_clear_bit "
      "@350000a0 @52800260 test_and_clear_bit")
print("V174_HIF mask=0xfb003 driver=19 fw_only=0x8000")
