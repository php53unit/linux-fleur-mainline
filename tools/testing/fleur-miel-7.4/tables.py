# SPDX-License-Identifier: GPL-2.0-only
"""Генерация фиксированных таблиц предварительного просмотра для проверенного модуля."""
import re
from pathlib import Path
import sys

refs, side, target = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
def table(text, name):
    block = text.split(name + '[]', 1)[1].split('};', 1)[0]
    block = re.sub(r'/\*.*?\*/|//[^\n]*', '', block, flags=re.S)
    assert not re.sub(r'[\s,={]|0x[0-9a-fA-F]+', '', block)
    words = [int(x,16) for x in re.findall(r'0x[0-9a-fA-F]+',block)]
    assert len(words)%2 == 0
    return list(zip(words[::2],words[1::2]))

if side == 'front':
    def sony(name):
        t = (refs/f'imx471_front_{name}_mipi_raw.c').read_text()
        return table(t,'addr_data_pair_init_imx471_'+name)+table(t,'addr_data_pair_preview_imx471_'+name)
    seq = sony('sunny')
    assert seq == sony('ofilm')
    # IMX471, 4× по gain2reg из заводского драйвера.
    seq += [(0x204,3),(0x205,0)]
    assert max(v for a,v in seq)<256
    r = dict(seq)
    assert [r[k] for k in [0x112,0x113,0x114,0x34c,0x34d,0x34e,0x34f]] == [10,10,3,9,16,6,208]
else:
    assert side == 'rear'
    t = (refs/'s5khm2sd_main_semco_mipi_raw.c').read_text().split('static void sensor_init(void)',1)[1].split('S5KHM2SD_SEMCO_LOG_DBG',1)[0]
    seq = []
    for line in t.splitlines():
        if line.strip() in ('','{'):
            continue
        m=re.fullmatch(r'\s*mdelay\((\d+)\);',line)
        if m:
            seq.append((0xffff,int(m[1])))
        else:
            m=re.fullmatch(r'\s*write_cmos_sensor\((0x\w+),\s*(0x\w+)\);\s*',line)
            assert m,line
            seq.append(tuple(int(x,16) for x in m.groups()))
    assert [v for a,v in seq if a==0xffff]==[1,5,3]
    hdr=(refs/'s5khm2sd_main_semco_mipi_raw.h').read_text()
    seq += table(hdr,'s5khm2sd_semco__init_setting')+table(hdr,'s5khm2sd_semco__preview_setting')
    assert seq.pop() == (0x100,0x100)
    r=dict(seq)
    assert (r[0x34c],r[0x34e],r[0x114],r[0x340])==(4000,3000,0x201,0x12c2)
    # Ручная выдержка в пределах кадра, без чтения калибровки EEPROM.
    seq += [(0x202,3800),(0x204,0x40)]
assert not any(a==0x100 or a==0x600 and v for a,v in seq)
assert all(0<=a<=65535 and 0<=v<=65535 for a,v in seq)
print(side,len(seq),'entries, stream off')
target.write_text('static const u16 init_regs[][2] = {\n'+''.join('\t{ 0x%04x, 0x%04x },\n'%x for x in seq)+'};\n')
