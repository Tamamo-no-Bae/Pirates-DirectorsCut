"""Preview builds for unused sailing-map town models (testing only, not a mod).

FUN_0046BAA0 loads the per-nation map models into 0x860980 + nation*0x10
(small, set, scat, puerto). Each name is referenced once as an imm32; we point
those at new strings placed in the .text zero slack (after the pillarbox code).

  A  small -> the unused large models (nav_s_lrg, nav_e_large, nav_f_lrg, nav_d_large)
  B  old generation: small -> xx_town_small, set -> xx_town_tiny, scat -> xx_town_scatter
usage: preview_map_models.py <in.exe> <out.exe> A|B
"""
import sys
src, dst, mode = sys.argv[1], sys.argv[2], sys.argv[3].upper()
d = bytearray(open(src, 'rb').read())
off = lambda va: va - 0x400000
SITES = {  # name -> (string VA, imm32 site)
 'nav_s_small.nif': (0x707504, 0x46BD6E), 'nav_s_set.nif': (0x7074F4, 0x46BDCD), 'nav_s_scat.nif': (0x7074E4, 0x46BE2C),
 'nav_e_small.nif': (0x7074C0, 0x46BEEA), 'nav_e_set.nif': (0x7074B0, 0x46BF49), 'nav_e_scat.nif': (0x7074A0, 0x46BFA8),
 'nav_f_small.nif': (0x70747C, 0x46C066), 'nav_f_set.nif': (0x70746C, 0x46C0C5), 'nav_f_scat.nif': (0x70745C, 0x46C124),
 'nav_d_small.nif': (0x707438, 0x46C1E2), 'nav_d_set.nif': (0x707428, 0x46C241), 'nav_d_scat.nif': (0x707418, 0x46C2A0)}
A = {'nav_s_small.nif': 'nav_s_lrg.nif', 'nav_e_small.nif': 'nav_e_large.nif',
     'nav_f_small.nif': 'nav_f_lrg.nif', 'nav_d_small.nif': 'nav_d_large.nif'}
B = {}
for n, old in (('s', 'sp'), ('e', 'en'), ('f', 'fr'), ('d', 'du')):
    B['nav_%s_small.nif' % n] = '%s_town_small.nif' % old
    B['nav_%s_set.nif' % n] = '%s_town_tiny.nif' % old
    B['nav_%s_scat.nif' % n] = '%s_town_scatter.nif' % old
swap = {'A': A, 'B': B}[mode]
pos = 0x6BFE10
for old, new in swap.items():
    sva, site = SITES[old]
    o = off(sva); assert d[o:o+len(old)] == old.encode(), old
    assert d[off(site):off(site)+4] == sva.to_bytes(4, 'little'), hex(site)
    s = new.encode() + b'\0'
    assert set(d[off(pos):off(pos)+len(s)]) <= {0} and pos + len(s) < 0x6C0000
    d[off(pos):off(pos)+len(s)] = s
    d[off(site):off(site)+4] = pos.to_bytes(4, 'little')
    pos += (len(s) + 3) & ~3
open(dst, 'wb').write(d)
print('preview %s: %d models redirected -> %s' % (mode, len(swap), dst))
