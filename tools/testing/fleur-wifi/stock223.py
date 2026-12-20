"""Бит OID у отправителя, основного потока и остановки из v205."""
from stock205 import check, wifi

check(wifi, "kalIoctlByBssIdx",
      "@910822d8 @d5033bbf @52800040 @aa1803e1 set_bit __wake_up "
      "wait_for_completion_timeout @340000f9 @32020bf6 "
      "@52800040 @aa1803e1 clear_bit up up")
check(wifi, "main_thread",
      "@910822f8 @52800040 @aa1803e1 test_and_clear_bit @34000d00 "
      "wlanQueryInformation wlanSetInformation")
print("V223_BIT flags=0x208 bit=2 submit=set main=test_clear stop=test_clear exit=clear")
