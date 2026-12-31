"""Сверка источников T0 и T1 в дампе SysTracker штатного ядра."""
from stock155 import check
from stock129 import kernel

# Указатель на формат и аргументы w4, w5 перед вызовом sprintf.
check(0x6aea18, 0xf9417909, 0xd00073c1, 0x9123f021)
if not kernel.startswith(b"[TRACKER] BUS_DBG_CON = (0x%x, 0x%x), T0= 0x%x, T1 = 0x%x\n\0", 0x15288fc):
    raise SystemExit("V159_FORMAT")
check(0x6aea28, 0x91001129, 0xb9400124)
check(0x6aea40, 0xf9417908, 0x91002108, 0xb9400105)
check(0x6aea5c, 0x94218bcf)
print("V159_DUMP T0=BUS_DBG_BASE+0x04 T1=BUS_DBG_BASE+0x08")
