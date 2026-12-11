"""Plot every town of a save's city table on worldmap/world_render.png (PPU 2, X0 -20, Y1 1290).
usage: plot_towns.py <save> <out.png> [scale=0.5]"""
import sys, struct
from PIL import Image, ImageDraw
d = open(sys.argv[1], 'rb').read(); out = sys.argv[2]; sc = float(sys.argv[3]) if len(sys.argv) > 3 else 0.5
def ok(o):
    for i in range(44):
        x, y = struct.unpack_from('<ii', d, o + i * 0x20)
        if not (0 < x < 600 and 0 < y < 600 and d[o + i * 0x20 + 0xC] < 8): return False
    return True
ct = next(o for o in range(len(d) - 0x1000) if ok(o))
names = [l.split(',')[0].strip() for l in open('worldmap/citynames_enu.txt', encoding='latin1').read().split('\n')[1:] if l.strip()]
im = Image.open('worldmap/world_render.png').convert('RGB'); im = im.resize((int(im.width * sc), int(im.height * sc)))
dr = ImageDraw.Draw(im)
P = lambda wx, wy: ((wx + 20) * 2 * sc, (1290 - wy) * 2 * sc)
COL = {0: (255, 220, 0), 1: (255, 60, 60), 2: (80, 140, 255), 3: (255, 150, 0), 4: (0, 0, 0), 5: (160, 90, 40), 6: (255, 255, 255), 7: (200, 0, 200)}
for i in range(128):
    b = ct + i * 0x20; x, y = struct.unpack_from('<ii', d, b); own = d[b + 0xC]; fl = struct.unpack_from('<I', d, b + 8)[0]
    if x == 0 and y == 0: continue
    px, py = P(x * 4, y * 4); r = 7 if i < 44 else 4
    if 44 <= i <= 46: dr.rectangle([px - 9, py - 9, px + 9, py + 9], outline=(0, 255, 0), width=3); dr.text((px + 11, py - 6), '%d %s' % (i, names[i]), fill=(0, 255, 0)); continue
    dr.ellipse([px - r, py - r, px + r, py + r], fill=COL.get(own, (128, 128, 128)), outline=(0, 0, 0))
    if i < 44: dr.text((px + 9, py - 6), names[i], fill=(255, 255, 255))
im.save(out); print(out, im.size)
