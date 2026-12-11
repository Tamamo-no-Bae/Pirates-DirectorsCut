"""pirate_haven_captain.nif = pirate_captain.nif (NIF 10.0.1.0) + the first mate's knife (pirate_haven_first_mate.nif,
NIF 10.1.0.0), so the seated haven clips (pir_hav_*) can animate 'dagger_hand' (under Bip01 R Hand) and 'dagger_table'
(under Dummy02, the first mate's +90 deg X rig node; copied as is so the clip tracks apply unchanged).
Blocks are appended (no renumbering); refs remapped via the loader's ref offsets; 10.1 -> 10.0.1.0 conversions:
  NiMaterialProperty / NiTexturingProperty: + u16 flags after the object header; texdesc: no 'has transform' bool;
  NiSourceTexture (external): no ref after the file name; NiTriStripsData: no keep/compress bytes, no 'has points'."""
import struct
import nif, nifview

def _objnet_end(raw):
    o = 4 + struct.unpack_from('<I', raw, 0)[0]
    o += 4 + 4 * struct.unpack_from('<I', raw, o)[0]
    return o + 4

def _conv(t, raw):
    if t in ('NiNode', 'NiTriStrips', 'NiIntegerExtraData', 'NiVertexColorProperty'):
        return raw
    if t == 'NiMaterialProperty':
        o = _objnet_end(raw); return raw[:o] + b'\0\0' + raw[o:]
    if t == 'NiSourceTexture':
        o = _objnet_end(raw); assert raw[o] == 1, 'internal texture'
        e = o + 1 + 4 + struct.unpack_from('<I', raw, o + 1)[0]
        return raw[:e] + raw[e + 4:]
    if t == 'NiTexturingProperty':
        o = _objnet_end(raw); out = bytearray(raw[:o]) + b'\0\0'
        r = nif.R(raw, o)
        def cp(n): out.extend(raw[r.o:r.o + n]); r.o += n
        def texdesc():
            cp(4 * 4 + 4)                                       # source, clamp, filter, uvset, PS2 L/K
            if r.bool(): r.o += 4 * 5 + 4 + 4 * 2               # drop texture transform
        cp(4); cnt = struct.unpack_from('<I', raw, r.o)[0]; cp(4)
        for _ in range(5):
            if raw[r.o]: cp(1); texdesc()
            else: cp(1)
        if raw[r.o]: cp(1); texdesc(); cp(24)
        else: cp(1)
        for k in range(4):
            if cnt > 6 + k:
                if raw[r.o]: cp(1); texdesc()
                else: cp(1)
        n = struct.unpack_from('<I', raw, r.o)[0]; cp(4)
        for _ in range(n):
            if raw[r.o]: cp(1); texdesc(); cp(4)
            else: cp(1)
        assert r.o == len(raw); return bytes(out)
    if t == 'NiTriStripsData':
        b = nif.R(raw, 0); nv = b.u16(); out = bytearray(raw[:2]); o = 4  # drop keep/compress
        b.o = 4; hv = b.bool()
        if hv: b.fs(3 * nv)
        flags = b.u16(); hn = b.bool()
        if hn: b.fs(3 * nv)
        if hn and flags & 4096: b.fs(6 * nv)
        b.fs(4)
        if b.bool(): b.fs(4 * nv)
        b.fs(2 * nv * (flags & 63)); b.u16(); ntri = b.u16(); ns = b.u16(); b.u16s(ns)
        assert raw[b.o] == 1, 'strips without points'
        out += raw[o:b.o] + raw[b.o + 1:]
        return bytes(out)
    raise ValueError(t)

def _with_children(raw, add):
    r = nif.R(raw, 0); b = {}; nif.av_object(r, b); o = r.o
    n = struct.unpack_from('<I', raw, o)[0]; kids = list(struct.unpack_from('<%di' % n, raw, o + 4)) + add
    return raw[:o] + struct.pack('<I%di' % len(kids), len(kids), *kids) + raw[o + 4 + 4 * n:]

def build():
    cap = nifview.pak_read('pirate_captain.nif'); fmd = nifview.pak_read('pirate_haven_first_mate.nif')
    cb, croots = nif.load(cap); fb, _ = nif.load(fmd)
    # header of the captain file
    r = nif.R(cap, cap.index(b'\n') + 1); ver = r.u32(); nblk = r.u32()
    types = [r.string() for _ in range(r.u16())]; idx = r.u16s(nblk); grp = r.u32()
    name = {b['_i']: b.get('name') for b in fb}
    take = [3, 78, 79, 80, 81, 82, 83, 58, 59, 60, 61, 62, 68, 2, 63, 64, 65, 66, 67]   # first-mate block numbers
    assert name[3] == 'Dummy02' and name[78] == 'dagger_table' and name[58] == 'dagger_hand'
    new = {old: nblk + k for k, old in enumerate(take)}
    blocks = [b['_raw'] for b in cb]
    for old in take:
        b = fb[old]; raw = bytearray(b['_raw'])
        for p in b['_refs']:
            v = struct.unpack_from('<i', raw, p)[0]
            if v >= 0:
                if b['type'] == 'NiNode' and old == 3 and v not in new: v = -1     # Dummy02: keep only dagger_table
                else: v = new[v]
            struct.pack_into('<i', raw, p, v)
        raw = bytes(raw)
        if old == 3:                                         # Dummy02: children = [dagger_table]
            rr = nif.R(raw, 0); bb = {}; nif.av_object(rr, bb); o = rr.o
            n = struct.unpack_from('<I', raw, o)[0]
            raw = raw[:o] + struct.pack('<Ii', 1, new[78]) + raw[o + 4 + 4 * n:]
        blocks.append(_conv(b['type'], raw))
        if b['type'] not in types: types.append(b['type'])
        idx.append(types.index(b['type']))
    hand = [b['_i'] for b in cb if b.get('name') == 'Bip01 R Hand'][0]
    blocks[0] = _with_children(blocks[0], [new[3]])
    blocks[hand] = _with_children(blocks[hand], [new[58]])
    out = bytearray(cap[:cap.index(b'\n') + 1]) + struct.pack('<II', ver, len(blocks))
    out += struct.pack('<H', len(types)) + b''.join(struct.pack('<I', len(t)) + t.encode() for t in types)
    out += struct.pack('<%dH' % len(idx), *idx) + struct.pack('<I', grp)
    for raw in blocks: out += b'\0\0\0\0' + raw
    out += struct.pack('<I', len(croots)) + b''.join(struct.pack('<i', x) for x in croots)
    data = bytes(out); chk, _ = nif.load(data)                # must parse back
    assert [b['name'] for b in chk if b['type'] == 'NiNode'][-2:] == ['dagger_table', 'dagger_hand']
    return data

if __name__ == '__main__':
    d = build(); bl, _ = nif.load(d); print(len(d), len(bl), [b.get('file') for b in bl if b['type'] == 'NiSourceTexture'])
