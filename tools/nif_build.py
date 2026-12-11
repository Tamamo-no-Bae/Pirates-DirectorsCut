"""Build a Pirates! map model (.nif, Gamebryo 10.1.0.0) from a compose_preview spec.

Meshes are baked into world space (one NiTriShape + NiTriShapeData each, strips become triangles);
their property blocks (texturing, material, alpha, z-buffer, vertex colour, ... plus any controllers and
source textures they reference) are copied byte-for-byte from the source NIFs with refs remapped.
usage: nif_build.py <spec.json> <out.nif>
"""
import sys, os, json, struct
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import compose_preview, nifview

HEADER = b'Gamebryo File Format, Version 10.1.0.0\n'

def sstr(x): x = x.encode('latin1'); return struct.pack('<I', len(x)) + x

def build(spec):
    out = [['NiNode', None]]                    # block 0 = Scene Root
    memo = {}
    def add(t, raw=None): out.append([t, raw]); return len(out) - 1
    def copy(src, i):
        key = (id(src), i)
        if key in memo: return memo[key]
        b = src[i]; n = add(b['type']); memo[key] = n
        raw = bytearray(b['_raw'])
        for off in b['_refs']:
            r, = struct.unpack_from('<i', raw, off)
            if r >= 0: struct.pack_into('<i', raw, off, copy(src, r))
        out[n][1] = bytes(raw); return n
    kids = []
    for part in spec:
        for m in compose_preview.load(part):
            src = m['_blocks']
            props = [copy(src, i) for t, i in sorted(m['pidx'].items())]
            P = np.asarray(m['pos'], dtype=np.float32); nv = len(P)
            used = np.unique(m['tris'])                      # drop vertices no triangle uses (picked pieces)
            remap = -np.ones(nv, dtype=np.int64); remap[used] = np.arange(len(used))
            P = P[used]; T = remap[m['tris']]; nv = len(P)
            assert nv < 65536 and len(T) < 65536, 'mesh too large'
            N = None if m['nrm'] is None else np.asarray(m['nrm'], dtype=np.float32)[used]
            UV = None if m['uv'] is None else np.asarray(m['uv'], dtype=np.float32)[used]
            C = None if m['vcol'] is None else np.asarray(m['vcol'], dtype=np.float32)[used]
            ctr = (P.min(0) + P.max(0)) / 2; rad = float(np.linalg.norm(P - ctr, axis=1).max())
            d = struct.pack('<HBB', nv, 0, 0) + b'\x01' + P.tobytes()
            d += struct.pack('<H', 1 if UV is not None else 0)
            d += (b'\x01' + N.tobytes()) if N is not None else b'\x00'
            d += struct.pack('<4f', *ctr, rad)
            d += (b'\x01' + C.tobytes()) if C is not None else b'\x00'
            if UV is not None: d += UV.tobytes()
            d += struct.pack('<H', 0)                       # consistency
            d += struct.pack('<HI', len(T), len(T) * 3) + b'\x01' + T.astype('<u2').tobytes() + struct.pack('<H', 0)
            di = add('NiTriShapeData', d)
            sh = sstr(m['name']) + struct.pack('<Ii', 0, -1) + struct.pack('<H', m['flags'])
            sh += struct.pack('<3f9ff', 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 1)
            sh += struct.pack('<I', len(props)) + b''.join(struct.pack('<i', p) for p in props) + struct.pack('<i', -1)
            sh += struct.pack('<ii', di, -1) + b'\x00'
            kids.append(add('NiTriShape', sh))
    root = sstr('Scene Root') + struct.pack('<Ii', 0, -1) + struct.pack('<H', 18)
    root += struct.pack('<3f9ff', 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 1) + struct.pack('<Ii', 0, -1)
    root += struct.pack('<I', len(kids)) + b''.join(struct.pack('<i', k) for k in kids) + struct.pack('<I', 0)
    out[0][1] = root
    types = []
    for t, _ in out:
        if t not in types: types.append(t)
    f = HEADER + struct.pack('<III', 0x0A010000, 0, len(out)) + struct.pack('<H', len(types))
    f += b''.join(sstr(t) for t in types) + b''.join(struct.pack('<H', types.index(t)) for t, _ in out)
    f += struct.pack('<I', 0)
    for t, raw in out: f += struct.pack('<I', 0) + raw
    f += struct.pack('<Ii', 1, 0)
    return f

if __name__ == '__main__':
    data = build(json.load(open(sys.argv[1])))
    open(sys.argv[2], 'wb').write(data)
    print(sys.argv[2], len(data), 'bytes')
