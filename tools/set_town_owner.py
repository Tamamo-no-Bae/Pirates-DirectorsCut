"""Set a major town's owner in a .pirates_savegame.
usage: set_town_owner.py <save> <city_index> <owner 0-7> [type]
+0x18 is the town TYPE (= owner for normal towns, 7 = founded Settlement); default sets it equal to owner, pass a 4th arg to set it separately.
City table = 128 x 0x20 bytes, located by scanning (sits right after the 0x45C00 ship block).
Writes owner to +0x0C (current owner) and +0x18 (owner copy the game also sets on capture)."""
import sys,struct
p,ci,own=sys.argv[1],int(sys.argv[2]),int(sys.argv[3])
typ=int(sys.argv[4]) if len(sys.argv)>4 else own
d=bytearray(open(p,'rb').read())
def ok(o):
    for i in range(44):
        x,y=struct.unpack_from('<ii',d,o+i*0x20)
        if not(0<x<600 and 0<y<600 and d[o+i*0x20+0xc]<8): return False
    return True
o=next(o for o in range(len(d)-0x1000) if ok(o))
b=o+ci*0x20
print('city table @%#x; city %d at (%d,%d) owner %d -> %d'%(o,ci,*struct.unpack_from('<ii',d,b),d[b+0xc],own))
print('type %d -> %d'%(struct.unpack_from('<i',d,b+0x18)[0],typ))
d[b+0xc]=own; struct.pack_into('<i',d,b+0x18,typ)
open(p,'wb').write(d)
