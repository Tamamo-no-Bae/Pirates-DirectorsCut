"""Borderless window at (0,0). Pair with Config.ini [User Settings] FullScreen = 0
(hidden vanilla key, default 1) to get a borderless windowed D3D device, which also
avoids the vanilla Alt+Tab (device-lost) crash.

Vanilla window code (FUN_004F48A0): style = fullscreen ? WS_POPUP|WS_VISIBLE (0x90000000)
: captioned window (0x10CB0000), placed at (w/8, h/8). The resize path
(FUN_004D3AB0, MoveWindow) also uses (w/8, h/8).

Patches:
  0x4F4939 and ebx,7F350000h -> and ebx,0      } style always 0x90000000
  0x4F493F add ebx,10CB0000h -> add ebx,90000000h }
  0x4F4964 / 0x4F4977 sar eax,3 -> xor eax,eax   CreateWindowEx y / x = 0
  0x4D3C27 / 0x4D3C36 sar eax,3 -> xor eax,eax   MoveWindow   y / x = 0
usage: patch_borderless.py <in.exe> <out.exe>   (in may equal out)
"""
import sys
src, dst = sys.argv[1], sys.argv[2]
d = bytearray(open(src, 'rb').read())
P = [(0x4F4939, '81e30000357f', '81e300000000'),
     (0x4F493F, '81c30000cb10', '81c300000090'),
     (0x4F4964, 'c1f803', '31c090'), (0x4F4977, 'c1f803', '31c090'),
     (0x4D3C27, 'c1f803', '31c090'), (0x4D3C36, 'c1f803', '31c090')]
for va, old, new in P:
    o = va - 0x400000; old = bytes.fromhex(old); new = bytes.fromhex(new)
    assert d[o:o+len(old)] == old, 'unexpected bytes at %x: %s' % (va, d[o:o+len(old)].hex())
    d[o:o+len(new)] = new
open(dst, 'wb').write(d)
print('borderless patch: %d sites -> %s' % (len(P), dst))
