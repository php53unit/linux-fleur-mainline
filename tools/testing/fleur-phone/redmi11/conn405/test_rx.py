"""Exercise the actual linked ARM64 receive path. No module insertion."""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess, sys
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn import arm64_const as reg
from build import PREFIX

BASE, BT, SP = 0x1000000, 0x2000000, 0x2100000
tail = BT + 8192
cpu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
cpu.mem_map(BASE, 0x100000)
cpu.mem_map(BT, 0x110000)
with TemporaryDirectory() as folder:
    elf, image = Path(folder)/'test', Path(folder)/'image'
    subprocess.check_call([PREFIX+'ld','-Ttext=0x1000000','--unresolved-symbols=ignore-all','--defsym=jiffies=0x10f0000',
                           '-e','gps_rx_entry',sys.argv[1],'-o',elf])
    subprocess.check_call([PREFIX+'objcopy','-O','binary','-j','.text',elf,image])
    cpu.mem_write(BASE,image.read_bytes())
    syms = {a[2]:int(a[0],16) for line in subprocess.check_output([PREFIX+'nm',elf]).splitlines()
            if len(a:=line.split())==3}
arm, prev = syms[b'armed'], syms[b'previous']
def stop(cpu, pc, size, data):
    cpu.emu_stop()
# Stop immediately before the original ACK transmit, TX handling, CRC failure or exit.
for pc in [0x7854,0x7914,0x77cc,0x7a70,0x7928]:
    cpu.hook_add(UC_HOOK_CODE,stop,begin=BASE+pc,end=BASE+pc)

def reset(expected, active=True):
    cpu.mem_write(tail+87,bytes([expected,(expected-1)&7,0,0,0,0,0,0]))
    cpu.mem_write(arm,bytes([active]))
    cpu.mem_write(prev,bytes(4128))

def packet(seq, kind=2, data=b'nmea', crc_ok=True):
    cpu.reg_write(reg.UC_ARM64_REG_SP,SP)
    cpu.mem_write(BT+80,data+b'\x21\x43')
    cpu.mem_write(SP,bytes([0x80|(seq<<3),kind<<4])+bytes(94))
    for r,v in {0:0x4321 if crc_ok else 0,19:0,20:kind,21:0x80|(seq<<3),
                22:BT,24:BT+80,25:len(data)}.items():
        cpu.reg_write(getattr(reg,'UC_ARM64_REG_X'+str(r)),v)
    cpu.emu_start(BASE+0x78a8,BASE+0xa700,count=100000)
    pc=cpu.reg_read(reg.UC_ARM64_REG_PC)-BASE
    if pc in (0x7854,0x7914):
        b=cpu.mem_read(SP+4,4)
        assert b[0]==b[3] and b[1:3]==bytes(2)
        return ('deliver' if pc==0x7854 else 'discard',b[0]&7)
    if pc==0x7928:
        assert cpu.reg_read(reg.UC_ARM64_REG_W19)==2**32-116
        return 'stale'
    if pc==0x77cc: return 'tx'
    if pc==0x7a70: return 'bad-crc'
    raise AssertionError(hex(pc))

for expected in range(8):
    for seq in range(8):
        gap=(seq-expected)&7
        for kind in (0,2,4,6):
            reset(expected)
            result=packet(seq,kind)
            if gap==0: assert result==('deliver',seq)
            elif gap==7: assert result==('discard',seq)
            elif gap<=3 and kind in (2,6):
                assert result==('discard',(expected-1)&7)
                assert cpu.mem_read(tail+87,1)[0]==expected
                assert packet(seq,kind)==('discard',seq)
                assert cpu.mem_read(arm,1)[0]==0
                assert packet((seq+1)&7,kind)==('deliver',(seq+1)&7)
                assert packet((seq+3)&7,kind)=='stale'
            else: assert result=='stale'
reset(1,False)
assert packet(3)=='stale'
for flag in (92,93,94):
    reset(1)
    cpu.mem_write(tail+flag,b'\1')
    assert packet(3)=='stale'
reset(1)
assert packet(3,crc_ok=False)=='bad-crc'
assert packet(3)==('discard',0)
assert packet(3,data=b'diff')=='stale'
reset(1)
assert packet(3,data=bytes(4095))==('discard',0)
assert packet(3,data=bytes(4095))==('discard',3)
reset(1)
assert packet(3)==('discard',0)
assert packet(1)==('deliver',1)
assert packet(3)==('discard',1)
reset(2)
assert packet(3)==("discard",1)
cpu.mem_write(0x10f0000,(251).to_bytes(8,"little"))
assert packet(3)=="stale"
print('OK: 256 sequence/channel combinations, guards, CRC, replay, wraparound, one-shot')
