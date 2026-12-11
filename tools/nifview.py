"""NIF (Pirates! 10.1.0.0) -> .glb (textures embedded) + software-rendered preview PNG.

usage: nifview.py <out_dir> <model.nif | pak-name.nif> [...]
  * names not found on disk are pulled from Assets\\*.FPK
  * writes <out_dir>/<name>.glb  (opens in Windows "3D Viewer")
           <out_dir>/<name>.png  (oblique preview like the sailing map)
"""
import sys, os, io, glob, json, struct, math
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nif, fpk

ASSETS = r"C:\Games\Sid Meier's Pirates\Assets"
_index = None
def pak_index():
    global _index
    if _index is None:
        _index = {}
        for p in sorted(glob.glob(os.path.join(ASSETS, '*.FPK'))):
            _, es = fpk.entries(p)
            for n, sz, off in es: _index.setdefault(n.lower(), (p, off, sz))
    return _index
def pak_read(name):
    e = pak_index().get(os.path.basename(name.replace('\\', '/')).lower())
    if not e: return None
    with open(e[0], 'rb') as f: f.seek(e[1]); return f.read(e[2])

_texcache = {}
ALIAS = {   # early test-scene names -> shipped textures
    '4show_ship_pinnace_alpha_for_color.tga': 'ship_pinnace.dds',
    '4show_ship_pinnace_alpha_for_transparency.tga': 'ship_pinnace_alpha_as_transparency.dds',
    '4show_ship_incidental.tga': 'ship_incidental.dds', '4show_ship_shrouds.tga': 'ship_shrouds.dds',
    'ship_masts_002.dds': 'ship_masts.dds', 'ship_ropes_dark.dds': 'ship_ropes.dds',
    'flag_jolly_001.dds': 'flag_pir.dds', 'flag_pennant_spanish.dds': 'pennant_spa.dds',
    # missing early treasure-galleon skins -> final ones (stand-ins; UVs may differ)
    'ship_treasure_galleon_forshow.dds': 'ship_treasure_galleon.dds',
    'ship_spanish_treasure_galleon_001.dds': 'ship_treasure_galleon.dds',
    'ship_spanish_treasure_galleon_001_alpha_objects.dds': 'ship_treasure_galleon_transparent.dds'}
SHOW_HIDDEN = False
def texture(name):
    key = os.path.basename(name.replace('\\', '/')).lower()
    key = ALIAS.get(key, key)
    if key not in _texcache:
        raw = pak_read(key)
        if raw is None and not key.endswith('.dds'): raw = pak_read(os.path.splitext(key)[0] + '.dds')
        img = None
        if raw is not None:
            try: img = Image.open(io.BytesIO(raw)).convert('RGBA')
            except Exception: img = None
        _texcache[key] = img
    return _texcache[key]

def meshes(blocks, roots):
    """yield dict(pos Nx3, nrm, uv, tris Mx3, tex name, alpha bool, color) in world space"""
    out = []
    def mat(b):
        R = np.array(b['r'], dtype=np.float64).reshape(3, 3)
        M = np.eye(4); M[:3, :3] = R * b['s']; M[:3, 3] = b['t']; return M
    def walk(i, P, inh):
        if i < 0: return
        b = blocks[i]
        if b['type'] not in ('NiNode', 'NiTriShape', 'NiTriStrips'): return
        if b['flags'] & 1 and not SHOW_HIDDEN: return              # hidden
        W = P @ mat(b)
        props = dict(inh)
        for pi in b['props']:
            if pi >= 0: props[blocks[pi]['type']] = blocks[pi]
        if b['type'] == 'NiNode':
            for c in b['children']: walk(c, W, props)
            return
        d = blocks[b['data']]
        if not d.get('verts'): return
        if 'strips' in d:
            tris = []
            for s in d['strips']:
                for k in range(len(s) - 2):
                    a, bb, c = s[k], s[k+1], s[k+2]
                    if a == bb or bb == c or a == c: continue
                    tris.append((a, bb, c) if k % 2 == 0 else (a, c, bb))
        else: tris = d['tris']
        if not tris: return
        v = np.array(d['verts']); v = (W[:3, :3] @ v.T).T + W[:3, 3]
        n = np.array(d['normals']) if d['normals'] else None
        if n is not None:
            n = (W[:3, :3] @ n.T).T; n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
        uv = np.array(d['uvs'][0]) if d['uvs'] else None
        tex = None
        tp = props.get('NiTexturingProperty')
        if tp and 'base' in tp['tex'] and tp['tex']['base']['source'] >= 0:
            tex = blocks[tp['tex']['base']['source']].get('file')
        mp = props.get('NiMaterialProperty')
        out.append(dict(src=i, flags=b['flags'], pidx={k: p['_i'] for k, p in props.items()}, name=b['name'], pos=v, nrm=n, uv=uv, tris=np.array(tris, dtype=np.uint32),
                        tex=tex, alpha='NiAlphaProperty' in props,
                        color=(mp['diffuse'] if mp else [1, 1, 1]), vcol=np.array(d['colors']) if d['colors'] else None))
    for r in roots: walk(r, np.eye(4), {})
    return out

# ---------------- glb ----------------
def write_glb(path, ms):
    buf = bytearray(); views = []; accs = []; meshes_j = []; mats = []; imgs = []; texs = []; tex_id = {}
    def add_view(data, target=None):
        while len(buf) % 4: buf.append(0)
        views.append(dict(buffer=0, byteOffset=len(buf), byteLength=len(data), **({'target': target} if target else {})))
        buf.extend(data); return len(views) - 1
    def add_acc(arr, comp, typ, target, minmax=False):
        v = add_view(arr.tobytes(), target)
        a = dict(bufferView=v, componentType=comp, count=len(arr), type=typ)
        if minmax: a['min'] = arr.min(0).tolist(); a['max'] = arr.max(0).tolist()
        accs.append(a); return len(accs) - 1
    prims = []
    for m in ms:
        P = m['pos'][:, [0, 2, 1]] * [1, 1, -1]                 # Z-up -> Y-up
        attrs = {'POSITION': add_acc(P.astype(np.float32), 5126, 'VEC3', 34962, True)}
        if m['nrm'] is not None:
            attrs['NORMAL'] = add_acc((m['nrm'][:, [0, 2, 1]] * [1, 1, -1]).astype(np.float32), 5126, 'VEC3', 34962)
        if m['uv'] is not None: attrs['TEXCOORD_0'] = add_acc(m['uv'].astype(np.float32), 5126, 'VEC2', 34962)
        idx = add_acc(m['tris'].reshape(-1).astype(np.uint32), 5125, 'SCALAR', 34963)
        mat = dict(pbrMetallicRoughness=dict(metallicFactor=0, roughnessFactor=1,
                   baseColorFactor=list(m['color']) + [1]), doubleSided=True)
        img = texture(m['tex']) if m['tex'] else None
        if img is not None and m['uv'] is not None:
            k = m['tex'].lower()
            if k not in tex_id:
                b = io.BytesIO(); img.save(b, 'PNG')
                imgs.append(dict(bufferView=add_view(b.getvalue()), mimeType='image/png'))
                texs.append(dict(source=len(imgs) - 1)); tex_id[k] = len(texs) - 1
            mat['pbrMetallicRoughness']['baseColorTexture'] = {'index': tex_id[k]}
            mat['pbrMetallicRoughness']['baseColorFactor'] = [1, 1, 1, 1]
            if m['alpha']: mat['alphaMode'] = 'MASK'; mat['alphaCutoff'] = 0.5
        mats.append(mat)
        prims.append(dict(attributes=attrs, indices=idx, material=len(mats) - 1))
    j = dict(asset=dict(version='2.0', generator='Pirates nifview'), scene=0, scenes=[dict(nodes=[0])],
             nodes=[dict(mesh=0)], meshes=[dict(primitives=prims)], materials=mats,
             buffers=[dict(byteLength=0)], bufferViews=views, accessors=accs)
    if imgs: j['images'] = imgs; j['textures'] = texs
    while len(buf) % 4: buf.append(0)
    j['buffers'][0]['byteLength'] = len(buf)
    js = json.dumps(j).encode(); js += b' ' * (-len(js) % 4)
    out = struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(buf))
    out += struct.pack('<II', len(js), 0x4E4F534A) + js + struct.pack('<II', len(buf), 0x004E4942) + bytes(buf)
    open(path, 'wb').write(out)

# ---------------- software render ----------------
def render(ms, size=640, yaw=-35, pitch=50):
    allp = np.concatenate([m['pos'] for m in ms]); c = (allp.min(0) + allp.max(0)) / 2
    cy, sy = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    cp, sp = math.cos(math.radians(pitch)), math.sin(math.radians(pitch))
    Rz = np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1]])
    Rx = np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]])       # tilt: look down at the model
    V = Rx @ Rz
    proj = [((V @ (m['pos'] - c).T).T) for m in ms]
    allv = np.concatenate(proj); ext = np.abs(allv[:, :2]).max() * 1.08 or 1
    sc = size / 2 / ext
    img = np.zeros((size, size, 3)); img[:] = (0.16, 0.2, 0.26); zb = np.full((size, size), -1e30)
    L = np.array([0.4, -0.5, 0.75]); L /= np.linalg.norm(L)
    for m, P in zip(ms, proj):
        sx = P[:, 0] * sc + size / 2; sy_ = size / 2 - P[:, 2] * sc; sz = P[:, 1] * -1
        tex = texture(m['tex']) if m['tex'] else None
        T = np.asarray(tex, dtype=np.float64) / 255 if tex is not None else None
        for a, b, cidx in m['tris']:
            x0, y0, x1, y1, x2, y2 = sx[a], sy_[a], sx[b], sy_[b], sx[cidx], sy_[cidx]
            den = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
            if abs(den) < 1e-12: continue
            xmin, xmax = int(max(0, min(x0, x1, x2))), int(min(size - 1, max(x0, x1, x2)) + 1)
            ymin, ymax = int(max(0, min(y0, y1, y2))), int(min(size - 1, max(y0, y1, y2)) + 1)
            if xmin >= xmax or ymin >= ymax: continue
            X, Y = np.meshgrid(np.arange(xmin, xmax) + .5, np.arange(ymin, ymax) + .5)
            w0 = ((y1 - y2) * (X - x2) + (x2 - x1) * (Y - y2)) / den
            w1 = ((y2 - y0) * (X - x2) + (x0 - x2) * (Y - y2)) / den
            w2 = 1 - w0 - w1
            ins = (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
            if not ins.any(): continue
            z = w0 * sz[a] + w1 * sz[b] + w2 * sz[cidx]
            sub = zb[ymin:ymax, xmin:xmax]; upd = ins & (z > sub)
            if not upd.any(): continue
            if T is not None and m['uv'] is not None:
                u = w0 * m['uv'][a, 0] + w1 * m['uv'][b, 0] + w2 * m['uv'][cidx, 0]
                v = w0 * m['uv'][a, 1] + w1 * m['uv'][b, 1] + w2 * m['uv'][cidx, 1]
                tx = (np.mod(u, 1) * (T.shape[1] - 1)).astype(int); ty = (np.mod(v, 1) * (T.shape[0] - 1)).astype(int)
                col = T[ty, tx]
                if m['alpha']: upd &= col[..., 3] > 0.5
                rgb = col[..., :3]
            else:
                rgb = np.broadcast_to(np.array(m['color'], dtype=float), X.shape + (3,))
            if m['vcol'] is not None:
                vc = w0[..., None] * m['vcol'][a, :3] + w1[..., None] * m['vcol'][b, :3] + w2[..., None] * m['vcol'][cidx, :3]
                rgb = rgb * vc
            if m['nrm'] is not None:
                nn = m['nrm'][a] + m['nrm'][b] + m['nrm'][cidx]; nn /= max(np.linalg.norm(nn), 1e-9)
                rgb = rgb * (0.55 + 0.45 * max(0.0, float(nn @ L)))
            sub[upd] = z[upd]; img[ymin:ymax, xmin:xmax][upd] = rgb[upd]
    return Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8))

if __name__ == '__main__':
    out = sys.argv[1]; os.makedirs(out, exist_ok=True)
    for a in sys.argv[2:]:
        data = open(a, 'rb').read() if os.path.exists(a) else pak_read(a)
        name = os.path.splitext(os.path.basename(a))[0]
        b, roots = nif.load(data)
        SHOW_HIDDEN = b'Version 10.0.' in data[:60]   # old files set bit 0 everywhere
        ms = meshes(b, roots)
        write_glb(os.path.join(out, name + '.glb'), ms)
        render(ms).save(os.path.join(out, name + '.png'))
        print(name, len(ms), 'meshes', sum(len(m['tris']) for m in ms), 'tris')
