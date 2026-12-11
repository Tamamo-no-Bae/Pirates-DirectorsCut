"""List every instruction that bounds the major towns (0x2C / 0x2B / loop ends at town 44) with context."""
import capstone, re, sys
d = open('orig/Pirates.exe', 'rb').read()
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32); md.skipdata = True
ins = list(md.disasm(d[0x1000:0x2bf000], 0x401000))
ends = [(0x8610e8, 0x20), (0x85BF74 + 44 * 0x94, 0x94), (0x85B170 + 44 * 16, 16)]
def hit(i):
    if i.mnemonic in ('cmp',) and re.search(r', 0x2[bcdef]$', i.op_str): return True
    for m in re.findall(r'0x[0-9a-f]+', i.op_str):
        v = int(m, 16)
        for e, st in ends:
            if e - 8 <= v < e + st and v > 0x100000: return True
    return False
for k, i in enumerate(ins):
    if hit(i):
        print('=' * 20, hex(i.address))
        for j in ins[k - 6:k + 4]: print('%s%08x  %s %s' % ('>' if j is i else ' ', j.address, j.mnemonic, j.op_str))
