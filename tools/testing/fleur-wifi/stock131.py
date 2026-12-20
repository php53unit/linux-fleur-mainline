"""Сверка двух модулей из vendor Xiaomi без загрузки в ядро."""
import hashlib
import re
import subprocess
import sys
from pathlib import Path


def module(path, digest):
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        raise SystemExit("V131_SHA256")
    print("SHA256", digest)
    return subprocess.check_output(
        ["aarch64-linux-gnu-objdump", "-dr", path], text=True)


def check(dis, name, markers):
    # Порядок в листинге не доказывает исполнение всех ветвей.
    body = dis.split("<" + name + ">:\n", 1)[1].split("\n\n", 1)[0]
    for marker in markers.split():
        pattern = (r"\b" + marker[1:] + r"\b" if marker.startswith("@")
                   else r"R_AARCH64_CALL26\s+" + marker + r"\b")
        match = re.search(pattern, body)
        if not match:
            raise SystemExit(name + " missing " + marker)
        body = body[match.end():]
    print(name, markers)


if __name__ == "__main__":
    wmt = module(sys.argv[1], "4ca66da05017f1179a7f980a3308063592b5276574719ac131ddefba3f815979")
    check(wmt, "mtk_wcn_wmt_assert_keyword", "@2a1f03e1 wmt_lib_trigger_assert_keyword @7100001f @1a9f17e0")
    check(wmt, "wmt_lib_trigger_assert_keyword", "osal_trylock_sleepable_lock wmt_ctrl osal_unlock_sleepable_lock")
    check(wmt, "wmt_ctrl_trg_assert", "wmt_dev_is_close mtk_wcn_stp_get_wmt_trg_assert @2a1f03e0 "
          "mtk_wcn_stp_wmt_trg_assert wmt_lib_set_host_assert_info stp_dbg_set_keyword")
    check(wmt, "stp_btm_trigger_assert_timeout_handler", "mtk_wcn_stp_coredump_start_get stp_btm_notify_assert_timeout_wq")
    check(wmt, "wmt_lib_btm_cb", "wmt_lib_cmb_rst")
    check(wmt, "wmt_lib_cmb_rst", "osal_test_and_set_bit mtk_wcn_stp_enable @blr osal_op_raise_signal "
          "wmt_dev_rx_event_cb wmt_lib_hw_rst wmt_lib_sw_rst osal_clear_bit @blr mtk_wcn_stp_assert_flow_ctrl")
    wifi = module(sys.argv[2], "251dff6b98a8c774bf99d5f04712ffe53d691504d13a33b3074b2dde8de8e0b9")
    check(wifi, "wifi_reset_start", "down dev_get_by_name @blr")
    check(wifi, "wifi_reset_end", "mtk_wcn_wmt_func_on dev_get_by_name @1280001a @1100075a @52802580 "
          "msleep dev_get_by_name @7100275f @7100275f @blr up")
