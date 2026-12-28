"""Build the draggable grip for the installed arm64 Fleur Phoc 0.46 session."""
import ctypes as c
import hashlib
from pathlib import Path
import struct

source = Path('/usr/local/lib/fleur-viewport/phoc')
data = bytearray(source.read_bytes())
if hashlib.sha256(data).hexdigest() != '0721891de4bd919a322b596071d350953cf5e2e24fceaf30fc1164be32e84908':
    raise SystemExit('Unsupported Phoc build')

# Use the system LLVM assembler, keeping all branches position independent.
llvm = c.CDLL('libLLVM-19.so')
ptr, string, integer = c.c_void_p, c.c_char_p, c.c_int
def call(name, result, types, *args):
    fn = getattr(llvm, 'LLVM' + name)
    fn.restype, fn.argtypes = result, types
    return fn(*args)

for part in ('TargetInfo','Target','TargetMC','AsmPrinter','AsmParser'):
    call('InitializeAArch64'+part, None, [])
target = call('GetTargetFromName', ptr, [string], b'aarch64')
machine = call('CreateTargetMachine', ptr, [ptr,string,string,string,integer,integer,integer],
               target,b'aarch64-linux-gnu',b'generic',b'',2,0,0)

def assemble(code):
    module = call('ModuleCreateWithName',ptr,[string],b'grip')
    asm = ('.text\n'+code+'\n').encode()
    call('SetModuleInlineAsm2',None,[ptr,string,c.c_size_t],module,asm,len(asm))
    error, buf = string(), ptr()
    if call('TargetMachineEmitToMemoryBuffer',integer,[ptr,ptr,integer,ptr,ptr],
            machine,module,1,c.byref(error),c.byref(buf)):
        raise RuntimeError(error.value)
    obj = c.string_at(call('GetBufferStart',ptr,[ptr],buf),call('GetBufferSize',c.c_size_t,[ptr],buf))
    for i in range(struct.unpack_from('<H',obj,60)[0]):
        header = struct.unpack_from('<II4Q',obj,struct.unpack_from('<Q',obj,40)[0]+64*i)
        if header[2] == 6:
            return obj[header[4]:header[4]+header[5]]
    raise ValueError('no text')

# Append instructions in the unused gap after .eh_frame and reserve
# x, y, initialized in zero-filled memory after .bss.
pc = 0x75600
state = 0x90e28
def branch(at, dest):
    return struct.pack('<I',0x14000000 | (((dest-at)//4) & 0x3ffffff))

def hook(at, code, *returns, calls=()):
    global pc
    data[at:at+4] = branch(at,pc)
    code = bytearray(assemble(code))
    for dest in calls:
        offset = code.index(bytes.fromhex('200020d4'))  # brk #1 -> bl
        code[offset:offset+4] = branch(pc+offset,dest)
        code[offset+3] |= 0x80
    for dest in returns:
        offset = code.index(bytes.fromhex('000020d4'))  # brk #0 placeholder
        code[offset:offset+4] = branch(pc+offset,dest)
    assert pc+len(code) < 0x76000 and not any(data[pc:pc+len(code)])
    data[pc:pc+len(code)] = code
    pc += len(code)

def address():
    return f'adr x9, #{state-pc}\n'

# phoc_viewport_get: share position across views and clamp on rotation.
hook(0x4df20,address()+"""
    ldr w10,[x9,#8]
    cbz w10,1f
    ldp w2,w1,[x9]
    sub w10,w26,#124
    sub w11,w20,#44
    cmp w2,w10
    csel w2,w2,w10,lt
    cmp w1,w11
    csel w1,w1,w11,lt
    add w2,w2,w27
    add w1,w1,w28
1:  stp w2,w1,[x21,#8]
    brk #0
""",0x4df24)

# phoc_pan_begin: use the first 40 logical pixels. Save the initial
# panel origin instead of the content origin for this gesture only.
hook(0x4e310,"""
    ldp w6,w7,[sp,#40]
    add w8,w6,#40
    scvtf d2,w8
    fcmp d9,d2
    b.ge 1f
    mov w8,#2
    str w8,[x19,#16]
    stp w6,w7,[x19,#24]
1:  stp d9,d8,[x19,#32]
    brk #0
""",0x4e314)

# phoc_pan_update: a grip drag owns the gesture through release.
# Touch-up may carry the down coordinates, so retain the last motion.
hook(0x4e460,address()+"""
    ldr w5,[x19,#16]
    cmp w5,#2
    b.eq 1f
    fcmpe d2,d0
    brk #0
1:  cbz w21,2f
    brk #0
2:  ldp w6,w7,[x19,#24]
    fcvtns w8,d9
    fcvtns w10,d10
    add w6,w6,w8
    add w7,w7,w10
    ldr w8,[x20,#80]
    subs w6,w6,w8
    csel w6,w6,wzr,ge
    subs w7,w7,w0
    csel w7,w7,wzr,ge
    sub w1,w1,#124
    sub w2,w2,#44
    cmp w6,w1
    csel w6,w6,w1,lt
    cmp w7,w2
    csel w7,w7,w2,lt
    stp w6,w7,[x9]
    mov w8,#1
    str w8,[x9,#8]
    brk #0
""",0x4e464,0x4e4a0,0x4e5e8)

# In phoc_renderer_render_output, paint a stable opaque backing just before
# the fitted view. Reuse the output clear rectangle (sp+72), including its
# transformed damage clip. The viewport scratch fits in sp+120..167, which
# the renderer only uses later for debug damage. Leave upper layers alone.
hook(0x3d8b4, """
    ldrb w0,[x28,#64]
    tbz w0,#0,1f
    mov x0,x28
    add x1,sp,#120
    brk #1
    cbz w0,1f
    ldr x0,[sp,#120]
    cmp x0,x20
    b.ne 1f
    ldr x0,[x19,#24]
    add x1,sp,#72
    brk #1
1:  mov x1,x28
    brk #0
""",0x3d8b8,calls=(0x4de30,0x19cf0))
struct.pack_into('<QQ',data,64+56*2+32,pc,pc)
struct.pack_into('<Q',data,64+56*3+40,state+12-0x8b5a8)
out = Path('phoc-grip')
out.write_bytes(data)
out.chmod(0o755)
