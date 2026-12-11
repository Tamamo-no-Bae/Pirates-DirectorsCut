"""Small Pirates! save editor.
  edit_save.py <save> favor <nation> <value>     player favor with a nation (short; negative = wanted, -N = N,000 gold)
  edit_save.py <save> soldiers <city> <count>    town garrison (stored /20, rounded to nearest)
  edit_save.py <save> pop <city> <people>        town population (byte +0x0D = people/200, max 255)
  edit_save.py <save> wealth <city> <value>      town wealth (int +0x14; /50 = economy level, max 199: 200+ crashes the map label)
  edit_save.py <save> show <city>
Player block (0x869A70, 0xD8 bytes) sits right before the ship block (0x45C00) that precedes the
city table (0x1000); +8 favor short[8], +0x18 rank {byte,byte}[8], +0x44 gold."""
import sys, struct
p, cmd = sys.argv[1], sys.argv[2]
d = bytearray(open(p, 'rb').read())
def ok(o):
    for i in range(44):
        x, y = struct.unpack_from('<ii', d, o + i * 0x20)
        if not (0 < x < 600 and 0 < y < 600 and d[o + i * 0x20 + 0xC] < 8): return False
    return True
ct = next(o for o in range(len(d) - 0x1000) if ok(o)); pb = ct - 0x45C00 - 0xD8
if cmd == 'favor':
    n, v = int(sys.argv[3]), int(sys.argv[4]); struct.pack_into('<h', d, pb + 8 + 2 * n, v)
elif cmd == 'soldiers':
    c, v = int(sys.argv[3]), int(sys.argv[4]); d[ct + c * 0x20 + 0xE] = max(0, min(127, round(v / 20)))
elif cmd == 'pop':
    c, v = int(sys.argv[3]), int(sys.argv[4]); d[ct + c * 0x20 + 0xD] = max(0, min(255, round(v / 200)))
elif cmd == 'wealth':
    c, v = int(sys.argv[3]), min(199, int(sys.argv[4])); struct.pack_into('<i', d, ct + c * 0x20 + 0x14, v)
if cmd != 'show': open(p, 'wb').write(d)
c = int(sys.argv[3]) if cmd in ('soldiers', 'show', 'pop', 'wealth') else 26
b = ct + c * 0x20
print('favor', struct.unpack_from('<8h', d, pb + 8), 'gold', struct.unpack_from('<i', d, pb + 0x44)[0],
      '| city', c, 'owner', d[b + 0xC], 'soldiers', d[b + 0xE] * 20, 'pop', d[b + 0xD] * 200,
      'wealth', struct.unpack_from('<i', d, b + 0x14)[0])
