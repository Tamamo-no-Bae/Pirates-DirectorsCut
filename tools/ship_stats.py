"""Dump the ship tables of the original exe into ship_stats.md (stats 0x723B08, 27 x 0x44; speed polar 0x724238).
usage: ship_stats.py [exe] [out.md]"""
import sys, struct
exe = sys.argv[1] if len(sys.argv) > 1 else 'orig/Pirates.exe'; out = sys.argv[2] if len(sys.argv) > 2 else 'ship_stats.md'
d = open(exe, 'rb').read(); g = lambda va: va - 0x400000
NAMES = ("War Canoe,Sloop,Brigantine,Coastal Barque,Fluyt,Merchantman,Frigate,Fast Galleon,Trade Galleon,Pinnace,"
         "Sloop of War,Brig,Barque,Large Fluyt,Large Merchantman,Large Frigate,War Galleon,Royal Galleon,Mail Runner,"
         "Royal Sloop,Brig of War,Ocean Barque,West Indiaman,East Indiaman,Ship of the Line,Flag Galleon,Treasure Galleon").split(',')
HULL = ['tartane', 'sloop', 'brig', 'barque', 'fluyt', 'merchantman', 'frigate', 'fast galleon', 'treasure galleon']
pol = [[struct.unpack('b', d[g(0x724238) + c * 16 + k:g(0x724238) + c * 16 + k + 1])[0] for k in range(16)] for c in range(9)]
L = ['# Sid Meier\'s Pirates! (2004) - ship tables (from the original exe)', '',
     'Stats table `0x723B08` (27 x 0x44 bytes). type = hull class (type % 9) + 9 x grade (type / 9).', '',
     '| # | Ship | Hull | Grade | Size | Handling | Role | Max crew | Max guns | Cargo | Top speed | Upwind | Beam/Length/Height | Anchor (x,y,z) |',
     '|---|---|---|---|---|---|---|---|---|---|---|---|---|---|']
for t in range(27):
    v = struct.unpack('<17i', d[g(0x723B08) + t * 0x44:g(0x723B08) + t * 0x44 + 0x44])
    p = pol[t % 9]; top = max(p); up = next((k for k in range(16) if p[k] > 0), None)
    L.append('| %d | %s | %s | %d | %d | %d | %s | %d | %d | %d | %d | %s | %d / %d / %d | %d, %d, %d |' % (
        t, NAMES[t], HULL[t % 9], t // 9, v[0], v[1], {0: 'merchant', 1: 'warship', 2: 'sloop'}.get(v[2], v[2]),
        v[3], v[4], v[5], top, '%d deg' % (up * 22.5) if up else '-', v[7], v[8], v[9], v[10], v[11], v[12]))
L += ['', 'Columns:',
      '* **Size** (+0x00, 3-8): size class; minimum loot roll and gold carried (gold = size x town wealth / 5).',
      '* **Handling** (+0x04, 2-12): turning; lower turns faster. Battles use the value of the hull class (grade 0 ship).',
      '* **Role** (+0x08): 0 merchant, 1 warship, 2 sloop (sets the ship behaviour field +0x2A to 2 or 3).',
      '* **Max crew / Max guns / Cargo** (+0x0C/+0x10/+0x14). Spawned ships get crew/3 + rand(crew/2), guns/3 + rand(guns/3) (even).',
      '* **Top speed / Upwind** come from the per-hull wind table below (not per grade): top = best value; upwind = the',
      '  closest angle to the wind with forward speed (0 deg = straight into the wind, 180 = wind astern).',
      '* **Beam/Length/Height** (+0x1C..+0x24) and **Anchor** (+0x28..+0x30) are model dimensions in model units, used by the',
      '  3D view; +0x18 is always 0x80, +0x34..+0x40 are 100 each (unused by direct references).', '',
      '## Speed by wind angle (`0x724238`, 9 hulls x 16 sectors of 22.5 deg; -1/-2 = backwards/stalled)', '',
      '| Hull | ' + ' | '.join('%g' % (k * 22.5) for k in range(16)) + ' |', '|---|' + '---|' * 16]
for c in range(9): L.append('| %s | ' % HULL[c] + ' | '.join(str(x) for x in pol[c]) + ' |')
open(out, 'w', encoding='utf-8').write('\n'.join(L) + '\n'); print(out)
