"""carrack_furled.nif = treasure_galleon_furled.nif without the furled fore course/topsail (no foremast on the
Carrack) and without the galleon figurehead (the Carrack hull has its own). Every other block is kept byte for byte.
usage: build_carrack_furled.py <out_dir>"""
import sys, os, struct, collections
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nifview, nif

HEADER = b'Gamebryo File Format, Version 10.1.0.0\n'
def sstr(x): x = x.encode('latin1'); return struct.pack('<I', len(x)) + x

def strips_data(d, tris):
    nv = len(d['verts']); P = np.array(d['verts'], np.float32)
    ctr = (P.min(0) + P.max(0)) / 2; rad = float(np.linalg.norm(P - ctr, axis=1).max())
    o = struct.pack('<HBB', nv, 0, 0) + b'\x01' + P.tobytes()
    o += struct.pack('<H', len(d['uvs']))
    o += (b'\x01' + np.array(d['normals'], np.float32).tobytes()) if d['normals'] else b'\x00'
    o += struct.pack('<4f', *ctr, rad)
    o += (b'\x01' + np.array(d['colors'], np.float32).tobytes()) if d['colors'] else b'\x00'
    for uv in d['uvs']: o += np.array(uv, np.float32).tobytes()
    o += struct.pack('<H', 0)
    o += struct.pack('<HH', len(tris), len(tris)) + struct.pack('<%dH' % len(tris), *([3] * len(tris)))
    o += b'\x01' + np.array(tris, '<u2').tobytes()
    return o

def main(outdir):
    data = nifview.pak_read('treasure_galleon_furled.nif')
    bl, roots = nif.load(data)
    raws = [b['_raw'] for b in bl]
    for b in bl:
        if b['type'] == 'NiTriStrips' and b['name'] == 'figurehead':          # hide (flags bit 0)
            r = bytearray(raws[b['_i']]); o = 4 + len(b['name']) + 4 + 4 * len(b['extra']) + 4
            struct.pack_into('<H', r, o, b['flags'] | 1); raws[b['_i']] = bytes(r)
        if b['type'] == 'NiTriStrips' and b['name'] == 'sails_furled':
            d = bl[b['data']]; W = np.eye(4); W[:3, :3] = np.array(b['r']).reshape(3, 3) * b['s']; W[:3, 3] = b['t']
            tris = []
            for s in d['strips']:
                for k in range(len(s) - 2):
                    a, c, e = s[k], s[k + 1], s[k + 2]
                    if a == c or c == e or a == e: continue
                    tris.append((a, c, e) if k % 2 == 0 else (a, e, c))
            # world position of each triangle needs the parent chain; the furled mesh's parents are pure offsets,
            # so classify by the same components measured in world space: fore sails sit at world y -800..-500
            par = {}
            for x in bl:
                for ch in x.get('children', []):
                    if ch >= 0: par[ch] = x['_i']
            M = np.eye(4); i = b['_i']
            while i is not None:
                x = bl[i]; Mi = np.eye(4); Mi[:3, :3] = np.array(x['r']).reshape(3, 3) * x['s']; Mi[:3, 3] = x['t']; M = Mi @ M; i = par.get(i)
            V = np.array(d['verts']); Vw = (M[:3, :3] @ V.T).T + M[:3, 3]
            keep = [t for t in tris if not (-800 < Vw[list(t)][:, 1].mean() < -500)]
            print('sails_furled: %d -> %d triangles' % (len(tris), len(keep)))
            raws[b['data']] = strips_data(d, keep)
    types = []; idx = []
    for b in bl:
        if b['type'] not in types: types.append(b['type'])
        idx.append(types.index(b['type']))
    f = HEADER + struct.pack('<III', 0x0A010000, 0, len(bl)) + struct.pack('<H', len(types))
    f += b''.join(sstr(t) for t in types) + struct.pack('<%dH' % len(idx), *idx) + struct.pack('<I', 0)
    for r in raws: f += struct.pack('<I', 0) + r
    f += struct.pack('<I', len(roots)) + b''.join(struct.pack('<i', r) for r in roots)
    os.makedirs(outdir, exist_ok=True); open(os.path.join(outdir, 'carrack_furled.nif'), 'wb').write(f)
    nif.load(f); print('carrack_furled.nif', len(f), 'bytes (re-parsed OK)')

if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'carrack_build'))
