"""Публикация идентификатора HIF и его очистка после complete."""
from stock207 import check, wifi

# X20 = GLUE_INFO + 0x67b10. После complete база восстанавливается в X19.
check(wifi, "hif_thread",
      "@528f6208 @72a000c8 @8b0802b4 @d5384116 @b945cac8 @aa1603e0 "
      "@f90033f4 @b900ca88 complete wakeup_source_unregister @f94033f3 "
      "@12800008 @f9009e7f @b900ca68")
print("V208_HIF task_field=1480 id_offset=0x67bd8 clear=0xffffffff")
