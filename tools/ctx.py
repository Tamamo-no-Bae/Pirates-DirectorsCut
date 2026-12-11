"""ctx.py <hexaddr>... : 8 instructions before / 14 after each address (orig exe)"""
import sys, capstone
d = open('orig/Pirates.exe', 'rb').read()
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32); md.skipdata = True
for a in sys.argv[1:]:
    a = int(a, 16); start = a - 48
    ins = list(md.disasm(d[start - 0x400000:start - 0x400000 + 200], start))
    k = next(i for i, x in enumerate(ins) if x.address == a) if any(x.address == a for x in ins) else 0
    print('=== %x' % a)
    for x in ins[max(0, k - 8):k + 14]: print('  %s%x %s %s' % ('>' if x.address == a else ' ', x.address, x.mnemonic, x.op_str))
