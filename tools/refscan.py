"""Find instructions in .text whose operand (disp32/imm32) points into [lo, hi).
Returns (insn_va, value, operand_offset_in_file). Verified by disassembling candidate starts."""
import struct, capstone
MD = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
def refs(d, lo, hi, text=(0x1000, 0x2BF000)):
    t0, tl = text; out = []
    t = d[t0:t0 + tl]
    for i in range(len(t) - 4):
        v = struct.unpack_from('<I', t, i)[0]
        if not (lo <= v < hi): continue
        fo = t0 + i
        for back in range(1, 8):
            st = fo - back
            ins = next(MD.disasm(bytes(d[st:st + 16]), st + 0x400000), None)
            if ins and ins.size > back and ins.size - back >= 4 and st + ins.size >= fo + 4 and ('%#x' % v) in ins.op_str:
                out.append((ins.address, v, fo, '%s %s' % (ins.mnemonic, ins.op_str))); break
    return out
if __name__ == '__main__':
    import sys
    d = open(sys.argv[1], 'rb').read()
    for a, v, fo, s in refs(d, int(sys.argv[2], 16), int(sys.argv[3], 16)): print('%x  %x  %s' % (a, v, s))
