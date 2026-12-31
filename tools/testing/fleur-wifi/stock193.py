"""Сопоставление ветвей HALT обработчика AXI в модуле Xiaomi и MiCode."""
from stock180 import check, raw, wifi

check(wifi, "mtk_axi_interrupt",
      "@b40002a1 @528f6208 @72a000c8 @f8686829 @5298d60a @72a0022a "
      "@aa0103f3 @8b0a0129 @885f7d2a @1100054a @880b7d2a @35ffffab "
      "@f8686820 halDisableInterrupt @39482268 @370000a8 @aa1303e0 "
      "kalSetIntEvent @52800020 @14000002 @2a1f03e0 @f9400bf3 @a8c27bfd @d65f03c0")
check(wifi, "kalSetIntEvent", "@52800020 set_bit __wake_up")

# В MiCode между этими действиями также присутствует журналирование.
body = raw.rsplit(b"static irqreturn_t mtk_axi_interrupt(", 1)[1].split(b"\n}", 1)[0]
for marker in (b"if (!prGlueInfo)", b"return IRQ_NONE;", b"u4HwIsrCount",
               b"halDisableInterrupt(", b"ulFlag & GLUE_FLAG_HALT",
               b"return IRQ_NONE;", b"kalSetIntEvent(", b"return IRQ_HANDLED;"):
    if marker not in body:
        raise SystemExit("V193_ORDER " + marker.decode())
    body = body.split(marker, 1)[1]
print("V193_AXI disable_before_halt=1 halt_bit=0 irq_bit=1 halt_return=0")
