"""Проверка развилок LK перед инициализацией Fastboot."""
from lk357 import calls, check, lk, require, table, u32

# Сравнение и таблица переходов читают одну глобальную переменную.
check(0x294de, "b44b04467b440c93")
check(0x296c6, "4a4b0c9ad3581b68632b07d005f053f8002045f094fdb0b9fff7bdfb")
check(0x2970c, "3a4b03220c99cb581a60e2e7")
check(0x296e2, "d6f731fe434878442cf003fe2ef0abfefaf7f7fd0446daf7f8fc214601f0abf8")
check(0x28e62, "f54cb7b07746f44b7c4404920592e6583368092b2dd8dfe803f0")
got = 0x294e6 + u32(0x297b0)
require(got == 0x28e6e + u32(0x29238), "GOT")
mode = u32(got + u32(0x297f0))
require(mode == u32(got + u32(0x2923c)), "mode")
require(mode != u32(got + u32(0x297f8)), "other flag")
targets = [0x28e7c + 2 * x for x in lk[0x28e7c:0x28e86]]
require(targets == [0x28fd8, 0x28fd8, 0x28f82, 0x28fd8, 0x28e86,
                    0x28fd8, 0x28e86, 0x28fd8, 0x28fd8, 0x28fd8], "TBB")
for dest, sites in ((0x28e5c, [0x296de]), (0x2a858, [0x296fe]),
                    (0x6478c, [0x28ea2, 0x28fa4, 0x28ff4]),
                    (0x50818, [0x50880])):
    require([pc for pc, target in calls.items() if target == dest] == sites, hex(dest))
check(0x28f82, "002034f03ef8ad4b8046e5582b6801332b6027f084f968b9")
check(0x64956, "18f0010f07460ed1002f89d120460c99fff787fd")
# При передаче управления есть отдельная очистка обеих записей.
check(0x28f70, "284641460094fff73dfe002037b0bde8f08f")
check(0x28bf4, "30b583b0069d74460095fef769f8")
check(0x28228, "6ab1")
check(0x28246, "28f015fb")
check(0x50874, "08b5084b7b44da6812b11868fff7caff054b7b449a6a22b1d869bde80840fff7c1bf08bd")
require(0x5087c + u32(0x50898) == table == 0x5088a + u32(0x5089c), "cleanup")
check(0x5082e, "0023e360236138bd")
print("V361_LK mode99=skip cleanup=address+size persistence=unknown")
