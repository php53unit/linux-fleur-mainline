#!/usr/bin/env python3
"""Проверка итогового DTB с помощью dtc."""
import re
import subprocess
import sys


def node(text, name):
    match = re.search(r'(?m)^\s*' + re.escape(name) + r'\s*\{', text)
    if not match:
        raise ValueError(f"Узел {name} отсутствует")
    depth = 1
    for i in range(match.end(), len(text)):
        depth += (text[i] == '{') - (text[i] == '}')
        if depth == 0:
            return text[match.end():i]
    raise ValueError(f"Узел {name} не закрыт")


def check(dtb, dtc):
    text = subprocess.check_output(
        [dtc, '-q', '-I', 'dtb', '-O', 'dts', dtb], text=True)
    wrap = node(text, 'pwrap@1000d000')
    assert '"mediatek,mt6781-pwrap"' in wrap
    assert 'status = "okay"' in wrap.split('mt6358-pmic')[0]
    pmic = node(wrap, 'mt6358-pmic')
    assert '"xiaomi,miel-mt6358-keys-pmic"' in pmic
    assert re.search(r'interrupts = <0x90 0x0*4>;', pmic)
    keys = node(pmic, 'keys')
    assert '"mediatek,mt6358-keys"' in keys
    power = node(keys, 'power')
    assert re.search(r'linux,keycodes = <0x0*74>;', power)
    assert 'wakeup-source;' in power


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit('Использование: test-dtb.py DTB DTC')
    check(*sys.argv[1:])
    print('DTB_OK')
