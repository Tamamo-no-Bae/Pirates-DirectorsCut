"""Relation-panel flags flag_<war|treaty>_<sfx>_<left|right>.dds for nations without them (pir/ind/mis/ven).
Templates = the four vanilla nations' flags of the same variant (identical geometry): pixels that agree across
all four are the pole, pixels that differ are cloth. Cloth coordinates: u = distance from the fitted pole line
(0 at the pole), v = position along the pole, normalised per u-band; the nation flag is sampled with its hoist
at the pole; shading = mean of the four templates' normalised luminance (designs average out).
usage: make_relation_flags.py <out_dir> <sfx>=<flag image or pak name> ...
"""
import sys, os, io
import numpy as np
from PIL import ImageFilter

class ndi:                                           # tiny PIL stand-ins (no scipy here)
    @staticmethod
    def binary_closing(m, iterations=1):
        im = Image.fromarray((m * 255).astype(np.uint8))
        for _ in range(iterations): im = im.filter(ImageFilter.MaxFilter(3))
        for _ in range(iterations): im = im.filter(ImageFilter.MinFilter(3))
        return np.asarray(im) > 127
    @staticmethod
    def binary_fill_holes(m):
        h, w = m.shape; pad = np.zeros((h + 2, w + 2), np.uint8); pad[1:-1, 1:-1] = m * 255
        im = Image.fromarray(pad); from PIL import ImageDraw
        ImageDraw.floodfill(im, (0, 0), 128)
        return (np.asarray(im)[1:-1, 1:-1] != 128)
    @staticmethod
    def gaussian_filter(a, sigma):
        lo, hi = float(a.min()), float(a.max()); sc = 255.0 / max(1e-6, hi - lo)
        im = Image.fromarray(((a - lo) * sc).astype(np.uint8)).filter(ImageFilter.GaussianBlur(sigma))
        return np.asarray(im).astype(np.float32) / sc + lo
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nifview
VAN = ('spa', 'eng', 'fre', 'dut')
def load(name):
    data = open(name, 'rb').read() if os.path.exists(name) else nifview.pak_read(name)
    return np.asarray(Image.open(io.BytesIO(data)).convert('RGBA')).astype(np.float32)

def make(variant, side, flag):
    T = np.stack([load('flag_%s_%s_%s.dds' % (variant, s, side)) for s in VAN])
    A = T[..., 3].max(0)
    diff = (T[..., :3].max(0) - T[..., :3].min(0)).max(-1)
    opaque = A > 8
    agree = opaque & (diff <= 40)
    rgb = T[0][..., :3]; lumt = rgb.mean(-1)
    polec = agree & (rgb[..., 0] > rgb[..., 2] + 25) & (lumt > 40)                  # gold/brown pole + finial
    ys, xs = np.nonzero(polec)
    P = np.stack([xs, ys], 1).astype(np.float64); c = P.mean(0)
    _, _, vt = np.linalg.svd(P - c, full_matrices=False); d = vt[0]                  # pole direction
    if d[1] < 0: d = -d                                                              # pointing down
    yy0, xx0 = np.mgrid[0:A.shape[0], 0:A.shape[1]]
    r0 = np.stack([xx0 - c[0], yy0 - c[1]], -1)
    poleband = np.abs(r0 @ np.array([-d[1], d[0]])) <= 2.5
    cloth = ndi.binary_fill_holes(ndi.binary_closing(opaque & (diff > 40), 1)) & opaque & ~poleband
    cloth &= ~(agree & (lumt < 70) & (A < 200))                                      # drop shadow stays
    n = np.array([-d[1], d[0]])
    yy, xx = np.mgrid[0:A.shape[0], 0:A.shape[1]]
    rel = np.stack([xx - c[0], yy - c[1]], -1)
    along = rel @ d; perp = rel @ n
    sgn = np.sign(np.median(perp[cloth]))
    u = np.clip(perp * sgn / max(1e-6, (perp[cloth] * sgn).max()), 0, 1)
    v = np.zeros_like(u)
    bands = np.clip((u * 24).astype(int), 0, 23)
    for b in range(24):
        m = cloth & (bands == b)
        if m.sum() < 2: continue
        lo, hi = along[m].min(), along[m].max(); v[m] = (along[m] - lo) / max(1e-6, hi - lo)
    lum = T[..., :3].mean(-1)
    norm = [l / max(1e-6, l[cloth].mean()) for l in lum]
    shade = ndi.gaussian_filter(np.where(cloth, np.mean(norm, 0), 1.0), 2.5)      # folds only, designs blurred away
    shade = np.clip(1 + 0.8 * (shade - 1), 0.6, 1.3)
    fh, fw = flag.shape[:2]
    # hoist at the pole; mirror when the cloth extends to the left so the design reads correctly
    left_of_pole = (n[0] * sgn) < 0
    fu = (1 - u) if left_of_pole else u
    sx = np.clip((fu * (fw - 1)).astype(int), 0, fw - 1); sy = np.clip((v * (fh - 1)).astype(int), 0, fh - 1)
    out = T[0].copy()
    col = flag[sy, sx, :3] * shade[..., None]
    out[cloth, :3] = np.clip(col[cloth], 0, 255)
    out[cloth, 3] = A[cloth]
    return Image.fromarray(out.astype(np.uint8))

if __name__ == '__main__':
    od = sys.argv[1]; os.makedirs(od, exist_ok=True)
    for arg in sys.argv[2:]:
        sfx, src = arg.split('=', 1)
        flag = load(src)
        for variant in ('war', 'treaty'):
            for side in ('left', 'right'):
                im = make(variant, side, flag)
                p = os.path.join(od, 'flag_%s_%s_%s.dds' % (variant, sfx, side))
                im.save(p, 'DDS', pixel_format='DXT3'); print(p)
