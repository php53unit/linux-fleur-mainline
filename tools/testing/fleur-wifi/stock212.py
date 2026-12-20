"""Различаем переход к созданию потоков и позднюю проверку результата probe."""
from stock211 import check, wifi

check(wifi, "wlanProbe",
      "wlanAdapterStart @340020e0 @52800024 @aa1303e0 @aa1403e1 @9400074a "
      "@2a1f03e2 wlanAdapterStart @39400328 @2a0003f8 @36200188 @340002f8 "
      "@12800096 @52800077 @35004116 kalIsResetting @72001c1f @54002740 "
      "@32020bf6 @528000f7 @140001f5 @2a1f03e4 @940006c7 "
      "@34000336 @52800022 @aa1303e0 @aa1403e1 @9400081f "
      "@b4002b29 @34002b0a @f9008128 @52800117 @17fffec4 "
      "@aa1403e0 @aa1503e1 @2a1f03e2 @9400074e @17fffd70 @17fffd6d")
print("V212_PROBE start=0x71ddc pre=0x71e90 back=0x71e24 reset=0x71e28 success=0x72324")
