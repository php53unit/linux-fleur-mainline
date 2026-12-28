"""Relink an offline copy only. No module loading or boot image writes."""
from pathlib import Path
from tempfile import TemporaryDirectory
from subprocess import check_output
from struct import pack
import os, hashlib, sys, shlex

SHA = 'a2b30b742da110eea6ad1ae89ace9e3a66d65d0f3d3d7e887b6d25f4eaece198'
PREFIX = os.environ.get('CROSS_COMPILE', 'aarch64-linux-gnu-')
SRC = Path(__file__).resolve().parent

def require(ok, why):
    if not ok:
        raise ValueError(why)

def build(source, out, tmp):
    original = source.read_bytes()
    require(hashlib.sha256(original).hexdigest() == SHA, 'wrong conn405 build')
    require(not out.exists(), 'output already exists')
    def run(*args):
        return check_output(args, cwd=tmp)
    cc = shlex.split(os.getenv('CC', PREFIX+'gcc'))
    flags = ['-O2', '-ffreestanding', '-fno-stack-protector', '-fno-pic',
             '-fno-asynchronous-unwind-tables', '-mgeneral-regs-only',
             '-mno-outline-atomics', '-mbranch-protection=pac-ret',
             '-ffixed-x18', '-Wall', '-Werror', '-c']
    for file in ('resync.c', 'entry.S'):
        run(*cc, *flags, SRC/file)
    (tmp/'input.ko').write_bytes(original)
    run(PREFIX+'objcopy', '--remove-section=.note.gnu.build-id', '--add-symbol', 'gps_rx_compare=.text:0x78d4,global',
        'input.ko', 'base.o')
    run(PREFIX+'ld', '-r', '--build-id=none', '-o', 'merged.o',
        'base.o', 'entry.o', 'resync.o')
    def undefined(file):
        return set(run(PREFIX+'nm', '-u', file).splitlines())
    require(undefined('input.ko') == undefined('merged.o'), 'changed kernel imports')
    symbols = {s[2]:int(s[0],16) for line in run(PREFIX+'nm','merged.o').splitlines()
               if len(s:=line.split()) == 3}
    require(symbols[b'bt411_read']==0x7710 and symbols[b'gps_rx_compare']==0x78d4,
            'unexpected text layout')
    run(PREFIX+'objcopy','--dump-section','.text=text.bin','merged.o')
    text = bytearray((tmp/'text.bin').read_bytes())
    require(text[:0xa49c] == original[64:64+0xa49c], 'changed original instructions')
    delta = symbols[b'gps_rx_entry'] - 0x78d0
    require(0 < delta < 2**27 and delta % 4 == 0, 'branch out of range')
    text[0x78d0:0x78d4] = pack('<I', 0x14000000 | (delta >> 2))
    # Editing with objcopy --update-section would drop .rela.text.
    merged = bytearray((tmp/'merged.o').read_bytes())
    offset = merged.index(original[64:64+0xa49c])
    merged[offset:offset+len(text)] = text
    (tmp/'changed.o').write_bytes(merged)
    run(PREFIX+'ld','-r','--build-id=sha1','changed.o','-o','result.ko')
    relocs = run(PREFIX+'readelf','-rW','result.ko')
    require(b'CALL26' in relocs and b'gps_rx_window' in relocs and
            b'gps_rx_compare' in relocs and relocs.count(b'R_AARCH64_') >=
            run(PREFIX+'readelf','-rW','input.ko').count(b'R_AARCH64_')+6,
            'lost relocations')
    run(PREFIX+'objcopy','--dump-section','.text=final.bin','result.ko')
    require((tmp/'final.bin').read_bytes()==text, 'text changed on final link')
    with out.open('xb') as f:
        f.write((tmp/'result.ko').read_bytes())

if __name__ == '__main__':
    with TemporaryDirectory() as d:
        build(Path(sys.argv[1]),Path(sys.argv[2]),Path(d))
