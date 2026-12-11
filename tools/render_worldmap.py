"""Render the sailing world (all [TerrainN] tiles of landscape.ini, incl. out-of-bounds ones like Bermuda)
top-down into one image: height from <name>_H.bmp (water level 127), colour from the terrain-type map
<name>_T.bmp (ids from landscapehills.ini: 1-5 ocean depth, 16/17/64 grass, 32/33 rock/forest, 48/49 sand),
plus hill shading. World units: x east, y north; tile pixel = XYScale units; (XPos, YPos) = north-west corner.
usage: render_worldmap.py <out.png> [px_per_unit=2] [--bounds]   (--bounds: playable area overlay)
"""
import sys, os, io, re
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nifview

args = [a for a in sys.argv[1:] if not a.startswith('--')]
out = args[0]; PPU = float(args[1]) if len(args) > 1 else 2.0
ini = nifview.pak_read('landscape.ini').decode('latin1')
secs = re.split(r'\n\[(Terrain\d+)\]', ini)
tiles = []
for i in range(1, len(secs), 2):
    kv = dict(re.findall(r'(\w+)\s*=\s*(\S+)', secs[i + 1]))
    tiles.append(kv)

def img(name, mode=None):
    try: im = Image.open(io.BytesIO(nifview.pak_read(name.lower())))
    except Exception: return None
    return np.array(im if mode is None else im.convert(mode))

X0, Y0, X1, Y1 = -20, -20, 1830, 1290                  # world window (a margin around every tile)
W, H = int((X1 - X0) * PPU), int((Y1 - Y0) * PPU)
canvas = np.zeros((H, W, 3), np.float32); canvas[:] = (18, 52, 96)    # open ocean
covered = np.zeros((H, W), bool)
TYPE_COL = {1: (40, 110, 160), 2: (45, 125, 170), 3: (55, 140, 175), 4: (70, 160, 180), 5: (95, 180, 185),
            16: (92, 140, 60), 17: (150, 165, 95), 64: (80, 130, 55), 32: (130, 120, 105), 33: (60, 95, 50),
            48: (220, 205, 150), 49: (190, 175, 130)}
WATER = 127

def place(k):
    h = img(k['Heightmap'])
    if h is None: return None
    t = img(k['Terrainmap'])
    s = float(k['XYScale']); x, y = float(k['XPos']), float(k['YPos'])
    th, tw = h.shape
    w2, h2 = max(1, int(round(tw * s * PPU))), max(1, int(round(th * s * PPU)))
    hz = np.array(Image.fromarray(h.astype(np.uint8)).resize((w2, h2), Image.BILINEAR)).astype(np.float32)
    tt = np.array(Image.fromarray(t.astype(np.uint8)).resize((w2, h2), Image.NEAREST)) if t is not None else None
    px = int(round((x - X0) * PPU)); py = int(round((Y1 - y) * PPU))          # YPos = north edge
    return hz, tt, px, py, s

def blit(dst, src, mask, px, py):
    h2, w2 = mask.shape
    ys, xs = slice(max(0, py), min(H, py + h2)), slice(max(0, px), min(W, px + w2))
    sy, sx = slice(ys.start - py, ys.stop - py), slice(xs.start - px, xs.stop - px)
    m = mask[sy, sx]
    dst[ys, xs][m] = src[sy, sx][m]
    return ys, xs, m

placed = [p for p in (place(k) for k in sorted(tiles, key=lambda k: -float(k['XYScale']))) if p]
# pass 1: water (shallows) of every tile, coarse tiles first; pass 2: land on top, fine tiles last
for hz, tt, px, py, s in placed:
    depth = np.clip((WATER - hz) / 45.0, 0, 1)[..., None]
    col = np.array((95, 180, 185), np.float32) * (1 - depth) + np.array((18, 52, 96), np.float32) * depth
    if tt is not None:
        for tid in (1, 2, 3, 4, 5):
            col[tt == tid] = col[tt == tid] * 0.6 + np.array(TYPE_COL[tid], np.float32) * 0.4
    blit(canvas, col, hz < WATER, px, py)
for hz, tt, px, py, s in placed:
    gy, gx = np.gradient(hz)
    shade = np.clip(1.0 + (gx - gy) * 0.06 / max(s, 0.05), 0.55, 1.35)[..., None]
    col = np.zeros(hz.shape + (3,), np.float32); col[:] = (92, 140, 60)
    if tt is not None:
        for tid, c in TYPE_COL.items():
            if tid > 5: col[tt == tid] = c
    alt = np.clip((hz - WATER) / 120.0, 0, 1)[..., None]
    col = col * (1 - 0.35 * alt) + np.array((150, 140, 120), np.float32) * 0.35 * alt
    blit(canvas, col * shade, hz >= WATER, px, py)

im = Image.fromarray(np.clip(canvas, 0, 255).astype(np.uint8))
if '--bounds' in sys.argv:
    # FUN_00460F50: ship position / 1000 / 250 = world units (checked: Port Royale's city coords land on Jamaica).
    # Sailing is turned back ("strayed too far") east of 451200 (1804.8), in the SE corner x>437300 & y<34680
    # (1749.2, 138.7) and in the NE corner x>215000 & y>270000 (860, 1080). Walking (land expeditions) is kept
    # inside 15000..437300 x 15000..280000 (60..1749.2 x 60..1120). patch_bounds.py widens: NE y 1150, walk 1790 x 1150.
    ov = Image.new('RGBA', im.size, (0, 0, 0, 0)); od = ImageDraw.Draw(ov)
    P = lambda x, y: ((x - X0) * PPU, (Y1 - y) * PPU)
    red = (220, 40, 40, 110)
    for (x0, y0, x1, y1) in ((1804.8, Y0, X1, Y1), (1749.2, Y0, X1, 138.72), (860, 1150, X1, Y1)):
        a0, b0 = P(x0, y1); a1, b1 = P(x1, y0); od.rectangle([a0, b0, a1, b1], fill=red)
    for (x0, y0, x1, y1) in ((1804.8, Y0, 1804.8, 138.72), (1749.2, Y0, 1749.2, 138.72), (1749.2, 138.72, 1804.8, 138.72),
                             (860, 1150, 860, Y1), (860, 1150, 1804.8, 1150), (1804.8, 138.72, 1804.8, 1150)):
        od.line([P(x0, y0), P(x1, y1)], fill=(255, 60, 60, 255), width=3)
    a0, b0 = P(60, 1150); a1, b1 = P(1790, 60)
    for k in range(int(a0), int(a1), 24): od.line([(k, b0), (k + 12, b0)], fill=(255, 220, 0, 255), width=2); od.line([(k, b1), (k + 12, b1)], fill=(255, 220, 0, 255), width=2)
    for k in range(int(b0), int(b1), 24): od.line([(a0, k), (a0, k + 12)], fill=(255, 220, 0, 255), width=2); od.line([(a1, k), (a1, k + 12)], fill=(255, 220, 0, 255), width=2)
    od.text((a0 + 6, b0 + 6), 'walking limit (land expeditions)', fill=(255, 220, 0, 255))
    od.text(P(1300, 1250), 'no sailing: "strayed too far"', fill=(255, 255, 255, 255))
    im = Image.alpha_composite(im.convert('RGBA'), ov).convert('RGB')
d = ImageDraw.Draw(im)
for x in range(0, 1801, 100):                                  # 100-unit grid with labels
    gx = int((x - X0) * PPU); d.line([(gx, 0), (gx, H)], fill=(255, 255, 255, 40), width=1); d.text((gx + 3, 3), str(x), fill=(255, 255, 255))
for y in range(0, 1201, 100):
    gy = int((Y1 - y) * PPU); d.line([(0, gy), (W, gy)], fill=(255, 255, 255, 40), width=1); d.text((3, gy + 3), str(y), fill=(255, 255, 255))
im.save(out)
print(out, im.size, len(placed), 'tiles')
