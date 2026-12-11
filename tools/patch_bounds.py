"""Widen the playable area (FUN_00460F50, 'You have strayed too far from the action') so Bermuda and Barbados
are reachable. Units: ship position/1000 (= 250 x world units).
  sailing NE corner (x > 215000 & y > 270000 turned back): y limit 270000 -> 287500 (world 1080 -> 1150, Bermuda 1121..1139)
  walking (land expeditions): x <= 437300 -> 447500 (world 1749 -> 1790, Barbados 1762..1781),
                              y <= 280000 -> 287500 (world 1120 -> 1150)
  Margins kept to the map edge: nav grid/terrain end at y 1172 (22 units), Venezuela coast tile ends at x 1807 (17).
usage: patch_bounds.py <in.exe> <out.exe>
"""
import sys, struct
src, dst = sys.argv[1], sys.argv[2]
d = bytearray(open(src, 'rb').read())
def put32(va, old, new):
    o = va - 0x400000; i = d.find(struct.pack('<I', old), o, o + 12)
    assert i >= 0, 'imm %#x not at %#x' % (old, va)
    d[i:i + 4] = struct.pack('<I', new)
NE_Y, W_X, W_Y = 287500, 447500, 287500     # world 1150 / 1790: grid ends at y 1172, terrain east edge 1807
put32(0x460F77, 0x41EB0, NE_Y - 1)                  # cmp edi, 270000  (sail NE: y > limit)
for va in (0x460FA1, 0x460FFF, 0x46100F):            # push-back target y*1000
    put32(va, 270000000, NE_Y * 1000)
put32(0x46117D, 0x445C0, W_Y - 1)                   # walk: y <= limit
put32(0x461185, 0x6AC34, W_X - 1)                   # walk: x <= limit
for va in (0x4611BA, 0x4611C2):                      # walk clamp x*1000
    put32(va, 0x1A10AB20, W_X * 1000)
for va in (0x4611E3, 0x4611EB):                      # walk clamp y*1000
    put32(va, 0x10B07600, W_Y * 1000)
open(dst, 'wb').write(d)
print('bounds: sail NE y<=%d, walk x<=%d y<=%d -> %s' % (NE_Y, W_X, W_Y, dst))
