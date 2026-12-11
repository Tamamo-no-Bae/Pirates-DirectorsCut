"""Put Venice (7) at war with one nation in an existing save (both directions); Pirates/Indians untouched.
Finds the 8x8 int war table (0x100 bytes, 1 = war) by its shape.
usage: set_venice_relations.py <save> [enemy=0 (Spain)]"""
import sys, struct
p = sys.argv[1]; enemy = int(sys.argv[2]) if len(sys.argv) > 2 else 0
d = bytearray(open(p, 'rb').read())
for o in range(len(d) - 256):
    w = struct.unpack_from('<64i', d, o)
    if all(v in (-1, 0, 1) for v in w) and all(w[32 + c] == 1 and w[c * 8 + 4] == 1 for c in range(4)):
        break
else: sys.exit('war table not found')
for a, b in ((7, enemy), (enemy, 7)): struct.pack_into('<i', d, o + (a + b * 8) * 4, 1)
open(p, 'wb').write(d)
w = struct.unpack_from('<64i', d, o); print('war table @%#x; Venice row %s col %s' % (o, w[56:64], [w[r * 8 + 7] for r in range(8)]))
