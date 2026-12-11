"""Unpack the Steam Pirates!.exe (PECompact 2 packed, v1.0.2 build 30927) by emulating its stub in unicorn.
Nothing is executed natively: Windows API calls of the stub are answered by small fakes.
  unpack_steam.py <steam Pirates!.exe> <out image.bin> [stop_va]
Writes the memory image 0x400000.. after the stub reaches stop_va (default 0x5F09AC = GOG entry point) and
prints which imports the stub resolved."""
import sys, struct, pefile
from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE, UC_HOOK_MEM_UNMAPPED, UC_PROT_ALL
from unicorn.x86_const import *

src, out = sys.argv[1], sys.argv[2]
STOP = int(sys.argv[3], 16) if len(sys.argv) > 3 else 0x5F09AC
pe = pefile.PE(src); img = pe.get_memory_mapped_image(); base = pe.OPTIONAL_HEADER.ImageBase
mu = Uc(UC_ARCH_X86, UC_MODE_32)
size = (len(img) + 0xFFF) & ~0xFFF
mu.mem_map(base, size, UC_PROT_ALL); mu.mem_write(base, img)
STACK, HEAP, API = 0x00100000, 0x10000000, 0x7F000000
mu.mem_map(STACK, 0x100000); mu.mem_map(HEAP, 0x4000000); mu.mem_map(API, 0x100000)
mu.mem_map(0x7FFD0000, 0x10000)                     # fake TEB/PEB page (fs not used by PECompact normally)
heap = [HEAP]
names, procs = {}, {}
def api_addr(name):
    if name not in procs:
        a = API + 0x10 * len(procs); procs[name] = a; names[a] = name; mu.mem_write(a, b'\xc3')
    return procs[name]
# patch the IAT with fake entries
for d in pe.DIRECTORY_ENTRY_IMPORT:
    for imp in d.imports:
        n = (imp.name or b'ord%d' % imp.ordinal).decode()
        mu.mem_write(imp.address, struct.pack('<I', api_addr(n)))
def rd(a, n=4): return struct.unpack('<I', mu.mem_read(a, 4))[0]
def cstr(a):
    s = b''
    while True:
        c = bytes(mu.mem_read(a, 1))
        if c == b'\0' or len(s) > 255: return s.decode('latin1')
        s += c; a += 1
ARGS = {'VirtualAlloc': 4, 'VirtualFree': 3, 'VirtualProtect': 4, 'LoadLibraryA': 1, 'GetProcAddress': 2,
        'GetModuleHandleA': 1, 'GetModuleFileNameA': 3, 'ExitProcess': 1, 'IsDebuggerPresent': 0, 'GetTickCount': 0}
resolved = []
def on_code(uc, addr, sz, _):
    if addr == STOP:
        uc.emu_stop(); return
    if addr in names:
        n = names[addr]; esp = uc.reg_read(UC_X86_REG_ESP); ret = rd(esp); a = [rd(esp + 4 + 4 * i) for i in range(5)]
        r = 0
        if n == 'VirtualAlloc':
            if a[0]: r = a[0]
            else:
                r = (heap[0] + 0xFFF) & ~0xFFF; heap[0] = r + ((a[1] + 0xFFF) & ~0xFFF)
        elif n in ('VirtualFree', 'VirtualProtect'):
            r = 1
            if n == 'VirtualProtect' and a[3]: uc.mem_write(a[3], struct.pack('<I', 0x40))
        elif n == 'LoadLibraryA': r = api_addr('lib:' + cstr(a[0]).lower()) | 0
        elif n == 'GetModuleHandleA': r = base if a[0] == 0 else api_addr('lib:' + cstr(a[0]).lower())
        elif n == 'GetProcAddress':
            pn = cstr(a[1]) if a[1] > 0xFFFF else 'ord%d' % a[1]; r = api_addr(pn); resolved.append(pn)
        elif n == 'GetModuleFileNameA': r = 0
        elif n == 'ExitProcess': print('ExitProcess!'); uc.emu_stop(); return
        else:
            print('unhandled API', n); uc.emu_stop(); return
        k = ARGS.get(n, 0)
        uc.reg_write(UC_X86_REG_EAX, r); uc.reg_write(UC_X86_REG_ESP, esp + 4 + 4 * k); uc.reg_write(UC_X86_REG_EIP, ret)
def on_unmapped(uc, access, addr, size, value, _):
    print('unmapped access at %#x (eip %#x)' % (addr, uc.reg_read(UC_X86_REG_EIP))); return False
mu.hook_add(UC_HOOK_CODE, on_code, begin=API, end=API + 0x100000)
mu.hook_add(UC_HOOK_CODE, on_code, begin=STOP, end=STOP)
mu.hook_add(UC_HOOK_MEM_UNMAPPED, on_unmapped)
mu.reg_write(UC_X86_REG_ESP, STACK + 0xF0000)
mu.mem_write(STACK + 0xF0000, struct.pack('<I', 0xDEAD0000))
entry = base + pe.OPTIONAL_HEADER.AddressOfEntryPoint
try:
    mu.emu_start(entry, 0xDEAD0000, count=2_000_000_000)
except Exception as e:
    print('emulation error:', e, hex(mu.reg_read(UC_X86_REG_EIP)))
print('stopped at %#x' % mu.reg_read(UC_X86_REG_EIP), '| APIs resolved:', len(resolved), '| __set_app_type by name:', '__set_app_type' in resolved, '| ordinal lookups:', sum(r.startswith('ord') for r in resolved))
open(out, 'wb').write(bytes(mu.mem_read(base, size)))
print('wrote', out, hex(size))
