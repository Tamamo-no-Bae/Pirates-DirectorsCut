"""Hor+ widescreen: keep the 4:3 vertical view, extend horizontally.

The camera frustum (FUN_0054AA00 calls in FUN_004D3AB0 / 0x4C8070 / 0x4D339E /
FUN_004D2950) is  l/r = +-(W/REF)*k,  t/b = +-(H/REF)*k,  with REF = 0x8CAC20.
Vanilla sets REF = WindowWidth, so 16:9 cuts the top/bottom (Vert-), including the
640x480 UI layer. We set REF = min(W, H*4/3): identical for 4:3 and taller, Hor+ for
wider screens.

Sites: 0x4D20CC (after Config.ini load)  mov [8CAC20],eax  -> call cave
       0x4D3AF2 (resolution change)       mov [8CAC20],esi  -> call cave ; nop
Cave @0x689355 (43 bytes int3 padding): preserves eax/ecx/edx.
usage: patch_widescreen.py <in.exe> <out.exe>   (in may equal out)
"""
import sys, struct
src, dst = sys.argv[1], sys.argv[2]
d = bytearray(open(src, 'rb').read())
off = lambda va: va - 0x400000
def rel(frm, ln, to): return struct.pack('<i', to - (frm + ln))
W, H, REF, CAVE = 0x8CAC18, 0x8CAC1C, 0x8CAC20, 0x689355
assert d[off(CAVE):off(CAVE)+43] == bytes([0xCC]) * 43, 'cave not free'
c = bytearray()
c += b'\x50\x51\x52'                                  # push eax/ecx/edx
c += b'\xa1' + struct.pack('<I', H)                   # mov eax,[H]
c += b'\xc1\xe0\x02'                                  # shl eax,2
c += b'\x31\xd2'                                      # xor edx,edx
c += b'\xb9\x03\x00\x00\x00'                          # mov ecx,3
c += b'\xf7\xf1'                                      # div ecx        -> H*4/3
c += b'\x8b\x0d' + struct.pack('<I', W)               # mov ecx,[W]
c += b'\x39\xc8'                                      # cmp eax,ecx
c += b'\x7e\x02'                                      # jle +2
c += b'\x89\xc8'                                      # mov eax,ecx    (min)
c += b'\xa3' + struct.pack('<I', REF)                 # mov [REF],eax
c += b'\x5a\x59\x58\xc3'                              # pop edx/ecx/eax ; ret
assert len(c) <= 43, len(c)
d[off(CAVE):off(CAVE)+len(c)] = c
s1, s2 = 0x4D20CC, 0x4D3AF2
assert d[off(s1):off(s1)+5] == b'\xa3' + struct.pack('<I', REF)
assert d[off(s2):off(s2)+6] == b'\x89\x35' + struct.pack('<I', REF)
d[off(s1):off(s1)+5] = b'\xe8' + rel(s1, 5, CAVE)
d[off(s2):off(s2)+6] = b'\xe8' + rel(s2, 5, CAVE) + b'\x90'
open(dst, 'wb').write(d)
print('widescreen patch (%d cave bytes) -> %s' % (len(c), dst))
