"""Источник указателя flavor_bin в платформенном драйвере Xiaomi."""
from stock230 import check, re, strings, wifi

for addr, offset, value in (("f17f4", "a0eb", "mediatek,wifi"),
                            ("f183c", "8c0e", "flavor_bin")):
    if not re.search(rf"\[\s*{offset}\]\s+{value}$", strings, re.M):
        raise SystemExit("V231_NAME")
    if not re.search(rf"^\s*{addr}: R_AARCH64_MOVW_UABS_G0_NC\s+\.rodata.str1.1\+0x{offset}$", wifi, re.M):
        raise SystemExit("V231_RELOC")
if not re.search(r"^\s*f1838: R_AARCH64_MOVW_UABS_G0_NC\s+mt66xx_driver_data_soc2_1x1\+0x8$", wifi, re.M):
    raise SystemExit("V231_FIELD")
check(wifi, "mtk_axi_probe",
      "@d2800013 @aa1303e2 of_find_compatible_node @b40003c0 "
      "@d2800015 @d2800001 @aa1503e2 of_property_read_string @35000260")
check(wifi, "wlanNetCreate",
      "@aa0103f7 wlanAdapterCreate @5299680a @f94006e8 @72a0022a @f82a6808")
print("V231_DT compatible=mediatek,wifi property=flavor_bin data=8 adapter=0x11cb40")
