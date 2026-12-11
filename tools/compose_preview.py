"""Preview composite map models (design mockups) with the nifview renderer.

usage: compose_preview.py <out.png> <spec.json>
spec: [{"nif": "oldtemple.nif", "meshes": ["lm_templeruins", ...] | null, "s": 0.8, "t": [x, y, z], "yaw": deg,
        "flatten": [[xmin, xmax, ymin, ymax, zmax], ...],
        "raise": [[xmin, xmax, ymin, ymax, zfrom, zset], ...], "pick": cluster, "k": 7}, ...]
"""
import sys, os, json, math
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nifview, nif

def piece(m, k, j):
    """k-means (fixed seed) of triangle centres in xy; keep cluster j, recentred on its xy centre"""
    tc = m['pos'][m['tris']].mean(1)[:, :2]
    rng = np.random.default_rng(1); best = None
    for trial in range(20):
        C = tc[rng.choice(len(tc), k, replace=False)]
        for it in range(50):
            lab = np.argmin(((tc[:, None] - C[None]) ** 2).sum(-1), 1)
            C = np.array([tc[lab == i].mean(0) if (lab == i).any() else C[i] for i in range(k)])
        sse = ((tc - C[lab]) ** 2).sum()
        if best is None or sse < best[0]: best = (sse, C, lab)
    _, C, lab = best
    m = dict(m); m['tris'] = m['tris'][lab == j]; m['pos'] = m['pos'] - np.array([C[j][0], C[j][1], 0])
    return m

def load(part):
    data = nifview.pak_read(part['nif'])
    b, roots = nif.load(data)
    nifview.SHOW_HIDDEN = b'Version 10.0.' in data[:60]
    ms = nifview.meshes(b, roots)
    for m in ms: m['_blocks'] = b
    keep = part.get('meshes')
    if keep: ms = [m for m in ms if m['name'] in keep]
    if 'pick' in part:                                   # one piece of a combined mesh (e.g. a single hut)
        ms = [piece(m, part.get('k', 7), part['pick']) for m in ms]
    s = part.get('s', 1.0); t = np.array(part.get('t', [0, 0, 0]), dtype=float)
    a = math.radians(part.get('yaw', 0)); R = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
    for m in ms:
        m['pos'] = (R @ (m['pos'] * s).T).T + t
        if m['nrm'] is not None: m['nrm'] = (R @ m['nrm'].T).T
    # raise / flatten reshape only the ground mesh ('ground', default: the first mesh); every other mesh of the part is
    # moved piece by piece (connected components, e.g. one palm) by the ground's height change under it, so trees keep
    # their shape instead of being squashed flat onto the plateau (2026-11-24).
    if part.get('raise') or part.get('flatten'):
        g = [m for m in ms if m['name'] == part.get('ground', ms[0]['name'])][0]; P = g['pos']; z0 = P[:, 2].copy()
        solid = np.ones(len(P), bool)                       # 'keep_alpha': raise skips the transparent shore-fade rim, so
        if 'keep_alpha' in part and g.get('uv') is not None:  # the raised ground slopes down under the walking terrain
            img = np.asarray(nifview.texture(g['tex']).convert('RGBA')); uv = np.asarray(g['uv']); H, W = img.shape[:2]
            solid = img[(np.mod(uv[:, 1], 1) * H).astype(int) % H, (np.mod(uv[:, 0], 1) * W).astype(int) % W, 3] >= 255 * part['keep_alpha']
        for x0, x1, y0, y1, zfrom, zset in part.get('raise', []):  # lift land (z > zfrom) inside a box to zset
            sel = (P[:, 0] >= x0) & (P[:, 0] <= x1) & (P[:, 1] >= y0) & (P[:, 1] <= y1) & (P[:, 2] > zfrom) & solid
            P[sel, 2] = np.maximum(P[sel, 2], zset)
        for x0, x1, y0, y1, zmax in part.get('flatten', []):     # clamp land inside a box down to zmax
            sel = (P[:, 0] >= x0) & (P[:, 0] <= x1) & (P[:, 1] >= y0) & (P[:, 1] <= y1) & (P[:, 2] > zmax)
            P[sel, 2] = zmax
        dz = P[:, 2] - z0
        for m in ms:
            if m is g: continue
            n = len(m['pos']); par = np.arange(n)
            def f(i):
                while par[i] != i: par[i] = par[par[i]]; i = par[i]
                return i
            for tri in m['tris']:
                r0 = f(tri[0])
                for v in tri[1:]: par[f(v)] = r0
            roots = np.array([f(i) for i in range(n)])
            for r in np.unique(roots):
                sel = roots == r; c = m['pos'][sel].mean(0)
                j = np.argmin(((P[:, :2] - c[:2]) ** 2).sum(1)); m['pos'][sel, 2] += dz[j]
    return ms

if __name__ == '__main__':
    out, spec = sys.argv[1], json.load(open(sys.argv[2]))
    ms = [m for p in spec for m in load(p)]
    nifview.render(ms, size=800).save(out)
    nifview.write_glb(os.path.splitext(out)[0] + '.glb', ms)
    print(out, len(ms), 'meshes')
