"""Сверка пути выделения DMA и порядка программирования RX в модуле Xiaomi."""
import sys

from stock131 import check, module

wifi = module(sys.argv[1], "385115f0919230b01884f2d3609f47ad579d675359b85a971333368b9b122749")
check(wifi, "mtk_axi_probe", "@9400055a @370008a0 of_reserved_mem_device_init_by_idx "
      "@34000200 @d10006d6 @9ad62138 @ea08031f dma_alloc_from_dev_coherent "
      "@340000a0 @b5fffb88 @a9000268 @f9000a69")
check(wifi, "halWpdmaInitRing", "@2a1f03e1 @d63f0100 halWpdmaInitTxRing halWpdmaInitRxRing "
      "@f9407aa8 @52800021 @d63f0100")
check(wifi, "halWpdmaInitRxRing", "@51000508 @b83a6ac8 kalDevRegWrite @b87b6ac1 "
      "@b87a6ac2 kalDevRegWrite @b87c6ac1 @b9400282 kalDevRegWrite")
