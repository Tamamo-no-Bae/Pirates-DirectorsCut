"""Build the Venetian Carrack ship actor (carrack.nif + carrack.kfm) from the early show galleon in
"cannonball splash 02.nif" (node pinnace_LODhigh, the parts with x > -700) on the treasure galleon's skeleton.

* The template is treasure_galleon.nif: every node keeps its name, transform and extra data, so all the
  treasure galleon KF clips (full sail, dismasted, destruction, flags, rudder) drive the Carrack unchanged.
* The early model is the treasure galleon's predecessor at ~1.235x scale: a uniform least-squares fit
  (yards and mast feet/tops -> spar/mast bones) maps it onto the skeleton.
* Removed from the template: its hull/mast/yard meshes, stern lantern glows, and all skinned sails, yards and
  ropes. Kept: the skinned, animated flags (flag_main, flag_stern).
* Rigid early parts are re-parented: hull pieces -> hull, RUDDER -> rudder, mast segments -> mast_* /
  mast_*_topsail / mast_*_flagstaf, yards -> their spar bones, F_Staff -> mast_flagstaff.
* Early sails are skinned with bone weights and emblem UVs (uv set 1) taken from the nearest vertex of the
  matching template sail (bind pose); ropes/shrouds/stays are skinned per vertex to the node of the nearest
  rigid part.
* Property blocks are cloned from template meshes (the early 10.0.1.0 property blocks are not valid in 10.1);
  the hull decal becomes ship_carrack.dds (the base stays ship_playercolor_<nation>).
usage: build_carrack.py <out_dir>
"""
import sys, os, re, struct
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nifview, nif

HEADER = b'Gamebryo File Format, Version 10.1.0.0\n'
def sstr(x): x = x.encode('latin1'); return struct.pack('<I', len(x)) + x
def mat(b):
    M = np.eye(4); M[:3, :3] = np.array(b['r']).reshape(3, 3) * b['s']; M[:3, 3] = b['t']; return M
def xf13(v):
    M = np.eye(4); M[:3, :3] = np.array(v[:9]).reshape(3, 3) * v[12]; M[:3, 3] = v[9:12]; return M
def to13(M):
    s = float(np.cbrt(abs(np.linalg.det(M[:3, :3])))) or 1.0
    return list((M[:3, :3] / s).ravel()) + list(M[:3, 3]) + [s]

# ---------------------------------------------------------------- template
T, TROOTS = nif.load(nifview.pak_read('treasure_galleon.nif'))
PAR = {}
for b in T:
    for c in b.get('children', []):
        if c >= 0: PAR[c] = b['_i']
def world(i):
    M = np.eye(4)
    while i is not None: M = mat(T[i]) @ M; i = PAR.get(i)
    return M
NODE = {b['name']: b['_i'] for b in T if b['type'] in ('NiNode', 'NiBillboardNode')}
SHAPE = {b['name']: b['_i'] for b in T if b['type'] in ('NiTriShape', 'NiTriStrips')}
NODE_T = {}                                         # node name -> overridden local translation
def _pennant_override():
    # the game hangs the pennant at Dummy_pennant (under the fore flagstaff); without a foremast, move mast_fore so
    # that point sits just above the main truck (clips only rotate mast_fore, they never key its translation)
    cur = world(NODE['Dummy_pennant'])[:3, 3]; top = world(NODE['mast_main_flagstaf'])[:3, 3]
    target = np.array([top[0], top[1], 2075.0])
    Rp = world(PAR[NODE['mast_fore']])[:3, :3]
    NODE_T['mast_fore'] = list(np.array(T[NODE['mast_fore']]['t']) + np.linalg.solve(Rp, target - cur))
KEEP_SKINNED = {'flag_main', 'flag_stern'}
REMOVE = set()
for b in T:
    if b['type'] not in ('NiTriShape', 'NiTriStrips'): continue
    if b.get('skin', -1) >= 0:
        if b['name'] not in KEEP_SKINNED: REMOVE.add(b['_i'])
    elif b['name'] != 'Box':
        REMOVE.add(b['_i'])
for b in T:                                         # lantern glow billboards go with the old stern
    if b['type'] == 'NiBillboardNode': REMOVE.add(b['_i'])

def tverts(i):
    """template shape vertices in world space (bind pose for skinned shapes)"""
    d = T[T[i]['data']]; v = np.array(d['verts']); W = world(i)
    return (W[:3, :3] @ v.T).T + W[:3, 3], d

BIND = {}                                           # bone node index -> bind world matrix
TW = {}                                             # template skinned shape -> (pos, weights[{bone: w}], uv1)
for b in T:
    if b['type'] != 'NiTriShape' or b.get('skin', -1) < 0: continue
    si = T[b['skin']]; sd = T[si['data']]; Wm = world(b['_i'])
    pos, d = tverts(b['_i'])
    wts = [dict() for _ in range(len(pos))]
    for k, bi in enumerate(si['bones']):
        BIND.setdefault(bi, Wm @ np.linalg.inv(xf13(sd['bones'][k]['xf'])))
        for vi, w in sd['bones'][k]['w']: wts[vi][bi] = w
    TW[b['name']] = (pos, wts, np.array(d['uvs'][1]) if len(d['uvs']) > 1 else None)

# ---------------------------------------------------------------- early model
nifview.SHOW_HIDDEN = True
E_BLK, _ = nif.load(nifview.pak_read('cannonball splash 02.nif'))
eroot = next(b['_i'] for b in E_BLK if b.get('name') == 'pinnace_LODhigh')
EARLY = [m for m in nifview.meshes(E_BLK, [eroot]) if m['pos'][:, 0].mean() > -700]

def ecenter(prefix):
    P = np.vstack([m['pos'] for m in EARLY if m['name'].startswith(prefix)]); return (P.min(0) + P.max(0)) / 2
def ez(prefix, top):
    P = np.vstack([m['pos'] for m in EARLY if m['name'].startswith(prefix)]); return P[np.argmax(P[:, 2]) if top else np.argmin(P[:, 2])]
gw = lambda n: world(NODE[n])[:3, 3]
PAIRS = [(ecenter('Y: Foreyard'), BIND.get(NODE['bone_spar_foresail'], world(NODE['bone_spar_foresail']))[:3, 3]),
         (ecenter('Y: Fore Topsail Yard'), gw('bone_spar_fore_topsail')),
         (ecenter('Y: Mainyard'), gw('bone_spar_mainsail')),
         (ecenter('Y: Main Topsail Yard'), gw('bone_spar_main_topsail')),
         (ecenter('mast_fore_base'), gw('mast_fore')), (ecenter('mast_main_base'), gw('mast_main')),
         (ecenter('mast_mizzen_base'), gw('mast_mizzen')),
         (ez('mast_main_top', True), np.array([0, 52, 2042.])), (ez('mast_fore_top', True), np.array([0, -715, 1818.]))]
A = np.array([[p[1], 1, 0] for p, _ in PAIRS] + [[p[2], 0, 1] for p, _ in PAIRS])
y = np.array([q[1] for _, q in PAIRS] + [q[2] for _, q in PAIRS])
S, TY, TZ = np.linalg.lstsq(A, y, rcond=None)[0]
def fit(P): P = np.asarray(P, dtype=np.float64) * S; P[:, 1] += TY; P[:, 2] += TZ; return P
print('fit: scale %.4f  dy %.1f  dz %.1f' % (S, TY, TZ))
for p, q in PAIRS: print('   %s -> %s (target %s)' % (np.round(p), np.round(fit([p])[0]), np.round(q)))

# part classification
MASTS = {'fore': ('mast_fore', 'mast_fore_topsail', 'mast_fore_flagstaf'), 'main': ('mast_main', 'mast_main_topsail', 'mast_main_flagstaf'),
         'mizzen': ('mast_mizzen', 'mast_mizzen_topsail', 'mast_mizzen_topsail'),
         'bowsprit': ('mast_bowsprit', 'mast_bowsprit_topsail', 'mast_bowsprit_flagstaf')}
YARDS = {'Y: Foreyard': 'bone_spar_foresail', 'Y: Fore Topsail Yard': 'bone_spar_fore_topsail', 'Y: Mainyard': 'bone_spar_mainsail',
         'Y: Main Topsail Yard': 'bone_spar_main_topsail', 'Y: spanker': 'spar_mizzen_lateen', 'Y: spritsail_yard': 'spar_spritsail_yard',
         'Y: Spritsail Topsail Yard': 'dummy_mast_spritsail_top'}
SAILS = {'s_foresail': ['saill_foresail_front', 'saill_foresail_back'], 's_fore_topsail': ['saill_fore_topsail'],
         's_mainsail': ['saill_mainsail_front', 'saill_mainsail_back'], 's_main_topsail': ['saill_main_topsail_front', 'saill_main_topsail_back'],
         's_mizzen_lateen': ['sail_mizzen_lateen'], 's_spritsail': ['saill_spritsail'], 's_spritsail_topsail': ['saill_spritsail_topsail']}
DROP_FORE = True                                    # user design: single main mast + lateen mizzen (+ bowsprit)
FORE_PARTS = ('mast_fore_', 'mast fore crowrails', 'Y: Foreyard', 'Y: Fore Topsail Yard', 's_foresail:', 's_fore_topsail:',
              # user: no mast/sails at the bow tip -> sprit topmast, its crow's nest, both sprit yards and sails go
              'mast_bowsprit_middle', 'mast_bowsprit_top', 'mast bowsprite crowrails', 'Y: Spritsail Topsail Yard',
              'Y: spritsail_yard', 's_spritsail:', 's_spritsail_topsail:')
def classify(name):
    n = name.strip()
    if n.startswith(('flag_', 'pennant_')): return ('drop', None)
    if DROP_FORE and n.startswith(FORE_PARTS): return ('drop', None)
    for k, (lo, mid, top) in MASTS.items():
        if n.startswith('mast_%s_' % k):
            seg = n.split('_')[-1]; return ('rigid', lo if seg in ('base', 'bottom') else mid if seg == 'middle' else top)
        if n.startswith('mast %s crowrails' % (k if k != 'bowsprit' else 'bowsprite')): return ('rigid', mid)
    if n in YARDS: return ('rigid', YARDS[n])
    if n == 'RUDDER': return ('rigid', 'rudder')
    if n == 'F_Staff': return ('rigid', 'mast_flagstaff')
    for k in SAILS:
        if n.startswith(k + ':'):
            if n.endswith(':1'): return ('drop', None)          # rope strip of the sail: tiled ropes -> grey bar at the yard
            return ('sail', k)
    if re.match(r'(RO!!! )?Rigging|rigging shrouds|Line', n): return ('rope', None)
    return ('rigid', 'hull')

# property sets cloned from template shapes; (template shape, {old texture file: new texture file})
PROPSET = {'hull': ('hull:0', {'ship_treasure_galleon.dds': 'ship_carrack.dds'}), 'alpha': ('hull:4', {}),
           'inc': ('hull:3', {}), 'mast': ('Editable Poly@#8', {}), 'rope': ('rigging_fore_stay_02', {}),
           'shroud': ('shrouds_main_p', {}), 'sail_main': ('saill_mainsail_front', {}), 'sail_top': ('saill_main_topsail_front', {}),
           'sail_stay': ('sail_mizzen_lateen', {}), 'cannon': ('hull:3', {'ship_incidental.dds': 'cannon_001.dds'})}
def propset_for(tex):
    t = (tex or '').lower()
    if 'forshow' in t or t == 'ship_spanish_treasure_galleon_001.dds': return 'hull'
    if 'alpha_objects' in t: return 'alpha'
    if 'masts' in t: return 'mast'
    if 'shrouds' in t: return 'shroud'
    if 'ropes' in t: return 'rope'
    if 'cannon' in t: return 'cannon'
    if 'sail_main' in t: return 'sail_main'
    if 'sail_top' in t: return 'sail_top'
    if 'sail_stay' in t: return 'sail_stay'
    return 'inc'

# ---------------------------------------------------------------- output assembly
out = []                                            # [type, raw]
def add(t, raw=None): out.append([t, raw]); return len(out) - 1
tmap = {}
def copy_t(i, tex_swap=None):
    """copy a template block (raw, refs remapped); NiSourceTexture swapped by file name when tex_swap given"""
    key = (i, tuple(sorted((tex_swap or {}).items())))
    if key in tmap: return tmap[key]
    b = T[i]
    if b['type'] == 'NiSourceTexture' and tex_swap and b.get('file') in tex_swap:
        raw = b['_raw']; n0 = struct.unpack_from('<I', raw, 0)[0]
        head = raw[:4 + n0] + struct.pack('<Ii', 0, -1)
        new = head + b'\x01' + sstr(tex_swap[b['file']]) + struct.pack('<i', -1) + raw[-13:]
        n = add('NiSourceTexture', new); tmap[key] = n; return n
    n = add(b['type']); tmap[key] = n
    raw = bytearray(b['_raw'])
    for off in b['_refs']:
        r, = struct.unpack_from('<i', raw, off)
        if r >= 0: struct.pack_into('<i', raw, off, copy_t(r, tex_swap) if T[r]['type'] in ('NiSourceTexture', 'NiTexturingProperty') else copy_node_or_block(r))
    out[n][1] = bytes(raw); return n

NEWKIDS = {}                                        # template node index -> [new block indices]
def copy_node_or_block(i):
    if i in tmap: return tmap[i]
    b = T[i]
    if b['type'] not in ('NiNode', 'NiBillboardNode'): return copy_t(i)
    n = add(b['type']); tmap[i] = n
    kids = [copy_node_or_block(c) for c in b['children'] if c >= 0 and c not in REMOVE] + NEWKIDS.get(i, [])
    raw = sstr(b['name']) + struct.pack('<I', len(b['extra'])) + b''.join(struct.pack('<i', copy_node_or_block(e)) for e in b['extra'])
    raw += struct.pack('<i', copy_node_or_block(b['controller']) if b['controller'] >= 0 else -1)
    raw += struct.pack('<H', b['flags']) + struct.pack('<3f9ff', *NODE_T.get(b['name'], b['t']), *b['r'], b['s'])
    raw += struct.pack('<I', len(b['props'])) + b''.join(struct.pack('<i', copy_node_or_block(p)) for p in b['props'])
    raw += struct.pack('<i', copy_node_or_block(b['collision']) if b['collision'] >= 0 else -1)
    raw += struct.pack('<I', len(kids)) + b''.join(struct.pack('<i', k) for k in kids)
    raw += struct.pack('<I', len(b['effects'])) + b''.join(struct.pack('<i', copy_node_or_block(e)) for e in b['effects'] if e >= 0)
    if b['type'] == 'NiBillboardNode': raw += struct.pack('<H', b['bbmode'])
    out[n][1] = raw; return n
_copy_t = copy_t
def copy_t(i, tex_swap=None):
    if T[i]['type'] in ('NiNode', 'NiBillboardNode'): return copy_node_or_block(i)
    return _copy_t(i, tex_swap)

PROPCACHE = {}
def props_for(key):
    if key not in PROPCACHE:
        if key == 'yard':                            # mast material + the rope alpha property: the early yard texture
            base = props_for('mast')                 # region has see-through parts (drawn as grey bars without alpha)
            ap = next(p for p in T[SHAPE['rigging_fore_stay_02']]['props'] if p >= 0 and T[p]['type'] == 'NiAlphaProperty')
            PROPCACHE[key] = base + [copy_t(ap)]
        else:
            src, swap = PROPSET[key]
            PROPCACHE[key] = [copy_t(p, swap) for p in T[SHAPE[src]]['props'] if p >= 0]
    return PROPCACHE[key]

def tri_list(m):
    used = np.unique(m['tris']); remap = -np.ones(len(m['pos']), dtype=np.int64); remap[used] = np.arange(len(used))
    return used, remap[m['tris']]

def shape_data(P, N, UVs, C, Tr):
    nv = len(P); P = P.astype(np.float32)
    ctr = (P.min(0) + P.max(0)) / 2; rad = float(np.linalg.norm(P - ctr, axis=1).max())
    d = struct.pack('<HBB', nv, 0, 0) + b'\x01' + P.tobytes()
    d += struct.pack('<H', len(UVs))
    d += (b'\x01' + N.astype(np.float32).tobytes()) if N is not None else b'\x00'
    d += struct.pack('<4f', *ctr, rad)
    d += (b'\x01' + C.astype(np.float32).tobytes()) if C is not None else b'\x00'
    for uv in UVs: d += np.asarray(uv, dtype=np.float32).tobytes()
    d += struct.pack('<H', 0)
    d += struct.pack('<HI', len(Tr), len(Tr) * 3) + b'\x01' + Tr.astype('<u2').tobytes() + struct.pack('<H', 0)
    return add('NiTriShapeData', d)

def tri_shape(name, flags, props, data, skin=-1):
    sh = sstr(name) + struct.pack('<Ii', 0, -1) + struct.pack('<H', flags)
    sh += struct.pack('<3f9ff', 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 1)
    sh += struct.pack('<I', len(props)) + b''.join(struct.pack('<i', p) for p in props) + struct.pack('<i', -1)
    sh += struct.pack('<ii', data, skin) + b'\x00'
    return add('NiTriShape', sh)

RIGID_PTS = []                                       # (points, node index) for rope skinning
def emit_rigid(m, node_name):
    ni = NODE[node_name]; Wi = np.linalg.inv(world(ni))
    used, Tr = tri_list(m); Pw = fit(m['pos'][used])
    RIGID_PTS.append((Pw, ni))
    P = (Wi[:3, :3] @ Pw.T).T + Wi[:3, 3]
    N = None if m['nrm'] is None else (Wi[:3, :3] @ m['nrm'][used].T).T
    if N is not None: N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)
    UV = [m['uv'][used]] if m['uv'] is not None else []
    C = None if m['vcol'] is None else m['vcol'][used]
    key = propset_for(m['tex'])
    if m['name'].strip() in YARDS: key = 'yard'
    if key.startswith('sail') and m['uv'] is not None: UV = UV + UV
    NEWKIDS.setdefault(ni, []).append(('rigid', m['name'], key, P, N, UV, C, Tr))

SKINNED = []
def emit_skinned(m, kind, sailkey=None):
    used, Tr = tri_list(m); Pw = fit(m['pos'][used])
    N = None if m['nrm'] is None else m['nrm'][used]
    UV0 = m['uv'][used] if m['uv'] is not None else np.zeros((len(Pw), 2))
    # the shipped square-sail textures carry a spar/furl strip in their top 32 rows (used by the galleon's own yard
    # meshes); the early sails map the whole texture -> squeeze their UVs into the cloth area below the strip
    vs = {'sail_top': 33 / 256, 'sail_main': 33 / 512}.get(propset_for(m['tex']))
    if vs is not None and kind == 'sail':
        UV0 = UV0.copy(); UV0[:, 1] = vs + np.clip(UV0[:, 1], 0, 1) * (0.995 - vs); UV0[:, 0] = 0.02 + np.clip(UV0[:, 0], 0, 1) * 0.96
    SKINNED.append((m['name'], kind, sailkey, propset_for(m['tex']), Pw, N, UV0, Tr))

def touches_fore(m):
    P = fit(m['pos'])
    fore = (P[:, 2] > 450) & (abs(P[:, 1] - (-640)) < 110) & (abs(P[:, 0]) < 60)
    sprit = (P[:, 1] < -1300) & (P[:, 2] > 480)                    # sprit topmast / spritsail rigging
    return bool((fore | sprit).any())
for m in EARLY:
    kind, arg = classify(m['name'])
    if kind == 'drop': continue
    if DROP_FORE and kind == 'rope' and (m['name'].startswith(('rigging shrouds Fore', 'Rigging Fore Yard')) or touches_fore(m)): continue
    if kind == 'rigid': emit_rigid(m, arg)
    elif kind == 'sail': emit_skinned(m, 'sail', arg)
    else: emit_skinned(m, 'rope')

BONED = NODE['Boned Objects']; WB = world(BONED); WBi = np.linalg.inv(WB)
ALLR = np.vstack([p for p, _ in RIGID_PTS]); ALLN = np.concatenate([np.full(len(p), n) for p, n in RIGID_PTS])
def bind_of(bi): return BIND.get(bi, world(bi))

def build_skinned(name, kind, sailkey, pkey, Pw, N, UV0, Tr):
    nv = len(Pw); W = [dict() for _ in range(nv)]; UV1 = None
    if kind == 'sail':
        src = [TW[s] for s in SAILS[sailkey]]
        SP = np.vstack([s[0] for s in src]); SW = sum((s[1] for s in src), [])
        SU = np.vstack([s[2] for s in src]) if all(s[2] is not None for s in src) else None
        UV1 = np.zeros((nv, 2))
        # match in normalised sail coordinates (2 main axes of the template sail, each set scaled to [0,1]) so the
        # edges at the yards get the yard weights and the belly gets the centre bone, whatever the cut of the sail
        C0 = SP.mean(0); ev, evec = np.linalg.eigh(np.cov((SP - C0).T)); ax = evec[:, np.argsort(ev)[::-1][:2]]
        def norm2(P):
            Q = (P - C0) @ ax; lo, hi = Q.min(0), Q.max(0); return (Q - lo) / np.maximum(hi - lo, 1e-6)
        SN, PN = norm2(SP), norm2(Pw)
        for k in range(nv):
            j = int(np.argmin(((SN - PN[k]) ** 2).sum(1))); W[k] = dict(SW[j])
            if SU is not None: UV1[k] = SU[j]
    else:
        for k in range(nv):
            j = int(np.argmin(((ALLR - Pw[k]) ** 2).sum(1))); W[k] = {int(ALLN[j]): 1.0}
    for k in range(nv):                              # top 4, normalised
        it = sorted(W[k].items(), key=lambda kv: -kv[1])[:4]; s = sum(w for _, w in it) or 1.0
        W[k] = {b: w / s for b, w in it}
    bones = sorted({b for w in W for b in w})
    P = (WBi[:3, :3] @ Pw.T).T + WBi[:3, 3]         # shape sits at identity under Boned Objects
    Nn = None if N is None else (WBi[:3, :3] @ N.T).T
    UVs = [UV0] + ([UV1] if pkey.startswith('sail') else [])
    data = shape_data(P, Nn, UVs, None, Tr)
    Wm = WB
    sd = struct.pack('<13f', *to13(np.linalg.inv(Wm))) + struct.pack('<I', len(bones))
    part_i = add('NiSkinPartition'); sd_i = add('NiSkinData')
    sd += struct.pack('<i', part_i) + b'\x01'
    for b in bones:
        bx = np.linalg.inv(bind_of(b)) @ Wm
        idx = [k for k in range(nv) if b in W[k]]
        pts = (bx[:3, :3] @ P[idx].T).T + bx[:3, 3] if idx else np.zeros((1, 3))
        c = (pts.min(0) + pts.max(0)) / 2; r = float(np.linalg.norm(pts - c, axis=1).max()) if idx else 0.0
        sd += struct.pack('<13f', *to13(bx)) + struct.pack('<4f', *c, r) + struct.pack('<H', len(idx))
        sd += b''.join(struct.pack('<Hf', k, W[k][b]) for k in idx)
    out[sd_i] = ['NiSkinData', sd]
    nb = len(bones); bl4 = list(range(nb)) + [0] * max(0, 4 - nb)
    pp = struct.pack('<I', 1) + struct.pack('<5H', nv, len(Tr), len(bl4), 0, 4) + struct.pack('<%dH' % len(bl4), *bl4)
    pp += b'\x01' + struct.pack('<%dH' % nv, *range(nv))
    wts = np.zeros((nv, 4), np.float32); bix = np.zeros((nv, 4), np.uint8)
    for k in range(nv):
        for j, (b, w) in enumerate(sorted(W[k].items(), key=lambda kv: -kv[1])): wts[k, j] = w; bix[k, j] = bones.index(b)
    pp += b'\x01' + wts.tobytes() + b'\x01' + Tr.astype('<u2').tobytes() + b'\x01' + bix.tobytes()
    out[part_i] = ['NiSkinPartition', pp]
    root = copy_node_or_block(TROOTS[0])
    si = add('NiSkinInstance', struct.pack('<ii', sd_i, root) + struct.pack('<I', nb) + b''.join(struct.pack('<i', tmap[b] if b in tmap else copy_node_or_block(b)) for b in bones))
    return tri_shape(name, 0x0E, props_for(pkey), data, si)

def venetian_hull():
    """ship_carrack.dds: the treasure galleon hull decal repainted - hull-side planking (lower half of the sheet)
    dark walnut, the green decorative bands black lacquer, gold kept; transparent areas still take the nation colour."""
    import io, colorsys
    from PIL import Image
    im = Image.open(io.BytesIO(nifview.pak_read('ship_treasure_galleon.dds'))).convert('RGBA')
    a = np.asarray(im).astype(np.float32) / 255.0
    rgb, al = a[..., :3], a[..., 3]
    mx, mn = rgb.max(-1), rgb.min(-1); v = mx; s = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-6), 0)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    h = np.zeros_like(v)
    d = np.maximum(mx - mn, 1e-6)
    h = np.where(mx == r, ((g - b) / d) % 6, np.where(mx == g, (b - r) / d + 2, (r - g) / d + 4)) * 60
    H, W = v.shape; yy = np.arange(H)[:, None] / H
    green = (h > 65) & (h < 170) & (s > 0.25) & (al > 0)
    xx = np.arange(W)[None, :] / W
    region = (yy >= 0.615) | ((xx >= 0.44) & (xx <= 0.74) & (yy >= 0.36) & (yy < 0.615))   # hull sides + stern transom
    wood = (h >= 10) & (h <= 48) & (s > 0.15) & (s < 0.75) & (v < 0.92) & (al > 0) & region
    out = rgb.copy()
    out[green] = (out[green].mean(-1, keepdims=True) * 0.28) * np.array([1.0, 0.92, 0.85])
    out[wood] = out[wood] * np.array([0.62, 0.48, 0.40])
    # the carved green/gold vine strip along the hull side read as yellow/black hazard stripes once recoloured:
    # its centre line (median green row per column, rows 334-372) is fitted with a cubic along the sheer and the
    # strip repainted as a plain crimson moulding, 9 px tall, with a gold line on each edge
    CRIM, GOLD = np.array([0.42, 0.07, 0.09]), np.array([0.80, 0.62, 0.25])
    cx, cy = [], []
    for x in range(W):
        ys = np.where(green[334:373, x])[0]
        if len(ys): cx.append(x); cy.append(334 + np.median(ys))
    cx, cy = np.array(cx), np.array(cy)
    x0, x1 = int(np.percentile(cx, 1)), int(np.percentile(cx, 99))
    co = np.polyfit(cx, cy, 3)
    for _ in range(2):                                  # drop outliers (the thin upper line) and refit
        keep = np.abs(np.polyval(co, cx) - cy) < 4; co = np.polyfit(cx[keep], cy[keep], 3)
    for x in range(x0, x1 + 1):
        yc = int(round(np.polyval(co, x))); y0, y1 = yc - 4, yc + 4
        out[y0:y1 + 1, x] = CRIM; out[y0, x] = GOLD; out[y1, x] = GOLD
        al[y0:y1 + 1, x] = np.maximum(al[y0:y1 + 1, x], 1.0)
    al = np.where(al < 0.8, 0.0, al)                 # graded alpha in the nation-colour panels = diagonal stripes
                                                     # laid out for the galleon hull ('hazard stripes' here): flat panels
    res = np.dstack([np.clip(out, 0, 1), al]) * 255
    bio = io.BytesIO(); Image.fromarray(res.astype(np.uint8), 'RGBA').save(bio, 'DDS', pixel_format='DXT5')
    return bio.getvalue()

BSET = {}
def main(outdir):
    if DROP_FORE: _pennant_override()
    # rigid shapes become new kids of their nodes; build their blocks first, then the tree (which pulls them in)
    for ni, lst in list(NEWKIDS.items()):           # merge per (node, material)
        groups = {}
        for g in lst: groups.setdefault(g[2], []).append(g)
        blocks = []
        for key, gl in groups.items():
            P, N, UV, C, Tr, off = [], [], [], [], [], 0
            nuv = min(len(g[5]) for g in gl); hasn = all(g[4] is not None for g in gl); hasc = all(g[6] is not None for g in gl)
            for _, name, _, p, n, uv, c, tr in gl:
                P.append(p); N.append(n if hasn else None); UV.append(uv[:nuv]); C.append(c); Tr.append(tr + off); off += len(p)
            P = np.vstack(P); N = np.vstack(N) if hasn else None; C = np.vstack(C) if hasc else None
            UVs = [np.vstack([u[k] for u in UV]) for k in range(nuv)]
            assert len(P) < 65536
            blocks.append(tri_shape('%s_%s' % (T[ni]['name'], key), 0x0E, props_for(key), shape_data(P, N, UVs, C, np.vstack(Tr))))
        NEWKIDS[ni] = blocks
    root = copy_node_or_block(TROOTS[0])            # whole template tree (minus REMOVE, plus rigid kids)
    groups = {}                                      # merge skinned parts per (kind, sail, material); ropes packed to <= 6 bones
    MAXB = 6
    for e in SKINNED:
        if e[1] != 'rope': groups.setdefault((e[1], e[2], e[3]), []).append(e); continue
        bs = {int(ALLN[int(np.argmin(((ALLR - p) ** 2).sum(1)))]) for p in e[4]}
        k = 0
        while True:
            key = ('rope', 'rope%d' % k, e[3]); cur = groups.get(key)
            if cur is None: groups[key] = [e]; BSET[key] = set(bs); break
            if len(BSET[key] | bs) <= MAXB: cur.append(e); BSET[key] |= bs; break
            k += 1
    sk = []
    for (kind, sailkey, pkey), gl in groups.items():
        P, N, U, Tr, off = [], [], [], [], 0
        hasn = all(g[5] is not None for g in gl)
        for g in gl: P.append(g[4]); N.append(g[5]); U.append(g[6]); Tr.append(g[7] + off); off += len(g[4])
        if kind == 'sail':                           # early sails are single-sided: add a back face (flipped normals)
            nv0 = off
            for g in gl: P.append(g[4]); N.append(None if g[5] is None else -g[5]); U.append(g[6])
            Tr = Tr + [t[:, ::-1] + nv0 for t in Tr]
        # sail meshes must be named 'sail*': the game collects them by that pattern (0x4BF168 'sail*', FUN_004BF130)
        # for the Cotton Sails whitening; the galleon's are saill_*/sail_*
        sk.append(build_skinned(('sail_' if kind == 'sail' else '') + '%s_%s' % (sailkey or kind, pkey), kind, None if kind == 'rope' else sailkey, pkey, np.vstack(P), np.vstack(N) if hasn else None, np.vstack(U), np.vstack(Tr)))
    # append skinned shapes to Boned Objects: rewrite that node's children list
    bo = tmap[BONED]; b = T[BONED]
    kids = [copy_node_or_block(c) for c in b['children'] if c >= 0 and c not in REMOVE] + sk
    raw = out[bo][1]
    # children list sits after: name, extra list, ctrl, flags, t r s, props list, collision
    o = 4 + len(b['name']); o += 4 + 4 * len(b['extra']) + 4 + 2 + 52; o += 4 + 4 * len(b['props']) + 4
    nold = struct.unpack_from('<I', raw, o)[0]
    raw = raw[:o] + struct.pack('<I', len(kids)) + b''.join(struct.pack('<i', k) for k in kids) + raw[o + 4 + 4 * nold:]
    out[bo][1] = raw
    types = []
    for t, _ in out:
        if t not in types: types.append(t)
    f = HEADER + struct.pack('<III', 0x0A010000, 0, len(out)) + struct.pack('<H', len(types))
    f += b''.join(sstr(t) for t in types) + b''.join(struct.pack('<H', types.index(t)) for t, _ in out)
    f += struct.pack('<I', 0)
    for t, raw in out: f += struct.pack('<I', 0) + raw
    f += struct.pack('<Ii', 1, root)
    os.makedirs(outdir, exist_ok=True)
    open(os.path.join(outdir, 'carrack.nif'), 'wb').write(f)
    kfm = nifview.pak_read('treasure_galleon.kfm').decode('latin1').replace('MODEL#treasure_galleon.nif#', 'MODEL#carrack.nif#')
    open(os.path.join(outdir, 'carrack.kfm'), 'wb').write(kfm.encode('latin1'))
    low = nifview.pak_read('treasure_galleon-lowend.kfm').decode('latin1').replace('MODEL#treasure_galleon-lowend.nif#', 'MODEL#carrack.nif#')
    open(os.path.join(outdir, 'carrack-lowend.kfm'), 'wb').write(low.encode('latin1'))
    open(os.path.join(outdir, 'ship_carrack.dds'), 'wb').write(venetian_hull())
    # player ships with copper plating swap the hull decal to <decal>_copper.dds (FUN at all.c ~104300)
    open(os.path.join(outdir, 'ship_carrack_copper.dds'), 'wb').write(nifview.pak_read('ship_treasure_galleon_copper.dds'))
    print('carrack.nif %d blocks, %d bytes; %d rigid groups, %d skinned shapes' % (len(out), len(f), len(NEWKIDS), len(sk)))

if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'carrack_build'))
