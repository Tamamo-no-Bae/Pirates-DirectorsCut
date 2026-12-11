"""Fix crash when a major town is owned by Indians (or anything > Pirate).

FUN_004600D0 (periodic town-event tick) counts major towns per owner into
int count[5] on the stack. Owner 5 increments count[5] == the function's
return address (+1 per Indian town) -> returns mid-instruction at 0x468130
-> crash. Owner 6 (Jesuit) silently corrupts a caller stack slot.

Part 1: each of the 4 unrolled steps  'cmp cl,0FFh / je skip'
                                  ->  'cmp cl,4    / ja skip'  (unsigned: skips -1 and 5..7)
Part 2: the later read `count[owner] > 2` (0x46020B) is also out of bounds for
owner > 4 and then calls FUN_0044EA50, which loops forever if that owner is at
war with nobody. A cave makes owner > 4 mean "no invasion fleet".

usage: patch_indian_town_crash.py <in.exe> <out.exe>   (in may equal out)
"""
import sys, struct
src, dst = sys.argv[1], sys.argv[2]
d = bytearray(open(src, 'rb').read())
off = lambda va: va - 0x400000
def rel(frm, ln, to): return struct.pack('<i', to - (frm + ln))

for va in (0x4600F7, 0x46010C, 0x460122, 0x460138):
    o = off(va)
    assert d[o:o+4] == bytes.fromhex('80f9ff74'), 'unexpected bytes at %x' % va
    d[o+2] = 0x04; d[o+3] = 0x77

CMP, SKIP, CONT, CAVE = 0x46020B, 0x4602BD, 0x460216, 0x6892A0
o = off(CMP)
assert d[o:o+11] == bytes.fromhex('837c8410020f8ea7000000'), 'unexpected bytes at 46020B'
assert d[off(CAVE):off(CAVE)+32] == bytes([0xCC]) * 32, 'cave not free'
c = bytearray()
c += bytes.fromhex('83f804')                          # cmp eax,4
c += b'\x0f\x87' + rel(CAVE + len(c), 6, SKIP)        # ja skip
c += bytes.fromhex('837c841002')                      # cmp dword [esp+eax*4+10h],2
c += b'\x0f\x8e' + rel(CAVE + len(c), 6, SKIP)        # jle skip
c += b'\xe9' + rel(CAVE + len(c), 5, CONT)            # jmp continue (push eax / call 44EA50)
d[off(CAVE):off(CAVE)+len(c)] = c
d[o:o+11] = b'\xe9' + rel(CMP, 5, CAVE) + b'\x90' * 6
open(dst, 'wb').write(d)
print('patched 4 count sites + invasion guard (%d cave bytes) -> %s' % (len(c), dst))
