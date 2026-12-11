"""Minimal NIF reader for Pirates! (2004) models: Gamebryo 10.1.0.0 (user version 0) and the older
10.0.1.0 files (e.g. the early test scene "cannonball splash 02.nif").
Covers the block types used by the map/town models. Layouts follow nif.xml for 10.1.0.0
(no block sizes in this version, so every block type must be parsed exactly).
Unknown block types raise, so gaps show up immediately.
"""
import struct

class R:
    def __init__(s, d, o=0, v=0x0A010000): s.d, s.o, s.v = d, o, v
    def u8(s):  v = s.d[s.o]; s.o += 1; return v
    def u16(s): v, = struct.unpack_from('<H', s.d, s.o); s.o += 2; return v
    def s16(s): v, = struct.unpack_from('<h', s.d, s.o); s.o += 2; return v
    def u32(s): v, = struct.unpack_from('<I', s.d, s.o); s.o += 4; return v
    def i32(s): v, = struct.unpack_from('<i', s.d, s.o); s.o += 4; return v
    def f32(s): v, = struct.unpack_from('<f', s.d, s.o); s.o += 4; return v
    def fs(s, n): v = struct.unpack_from('<%df' % n, s.d, s.o); s.o += 4 * n; return list(v)
    def u16s(s, n): v = struct.unpack_from('<%dH' % n, s.d, s.o); s.o += 2 * n; return list(v)
    def bool(s): return s.u8() != 0
    def string(s): n = s.u32(); v = s.d[s.o:s.o+n].decode('latin1'); s.o += n; return v
    def ref(s):
        if hasattr(s, 'rp'): s.rp.append(s.o)          # byte offsets of block refs (for the writer)
        return s.i32()
    def refs(s): return [s.ref() for _ in range(s.u32())]

def obj_net(r, b):
    b['name'] = r.string(); b['extra'] = r.refs(); b['controller'] = r.ref()

def av_object(r, b):
    obj_net(r, b)
    b['flags'] = r.u16(); b['t'] = r.fs(3); b['r'] = r.fs(9); b['s'] = r.f32()
    b['props'] = r.refs(); b['collision'] = r.ref()

def time_ctrl(r, b):
    b['next'] = r.ref(); b['cflags'] = r.u16(); r.fs(4); b['target'] = r.ref()

def keygroup(r, nval, offs=None):
    n = r.u32()
    if n == 0: return []
    kt = r.u32(); keys = []
    for _ in range(n):
        t = r.f32()
        if offs is not None: offs.append(r.o)        # byte offset of the key value (for patching)
        v = r.fs(nval)
        if kt == 2: r.fs(2 * nval)
        elif kt == 3: r.fs(3)
        keys.append((t, v))
    return keys

def texdesc(r):
    td = {'source': r.ref(), 'clamp': r.u32(), 'filter': r.u32(), 'uvset': r.u32()}
    r.s16(); r.s16()                       # PS2 L/K
    if r.v >= 0x0A010000 and r.bool(): r.fs(5); r.u32(); r.fs(2)  # texture transform (10.1+)
    return td

def geom_data(r, b, strips):
    nv = r.u16()
    if r.v >= 0x0A010000: r.u8(); r.u8()              # keep/compress flags (10.1+)
    b['verts'] = [r.fs(3) for _ in range(nv)] if r.bool() else []
    flags = r.u16(); nuv = flags & 63
    hasn = r.bool()
    b['normals'] = [r.fs(3) for _ in range(nv)] if hasn else []
    if hasn and (flags & 4096): r.fs(6 * nv)          # tangents + bitangents
    r.fs(4)                                           # center, radius
    b['colors'] = [r.fs(4) for _ in range(nv)] if r.bool() else []
    b['uvs'] = [[r.fs(2) for _ in range(nv)] for _ in range(nuv)]
    r.u16()                                           # consistency
    if strips is None: return nv                      # NiParticlesData continues itself
    ntri = r.u16()
    if strips:
        ns = r.u16(); lens = r.u16s(ns); b['strips'] = []
        if r.v < 0x0A000103 or r.bool():              # 'Has Points' only from 10.0.1.3
            for L in lens: b['strips'].append(r.u16s(L))
    else:
        r.u32(); b['tris'] = []
        if r.v < 0x0A000103 or r.bool(): b['tris'] = [r.u16s(3) for _ in range(ntri)]
        for _ in range(r.u16()): r.u16s(r.u16())      # match groups

def bounding_volume(r):
    k = r.u32()
    if k == 0: r.fs(4)                 # sphere
    elif k == 1: r.fs(15)              # box: center, 3 axes, extents
    elif k == 2: r.fs(8)               # capsule
    elif k == 4: [bounding_volume(r) for _ in range(r.u32())]
    elif k == 5: r.fs(7)               # half space
    else: raise ValueError('bounding volume %d' % k)

def parse_block(r, t):
    b = {'type': t}
    if t in ('NiNode', 'NiBillboardNode'):
        av_object(r, b); b['children'] = r.refs(); b['effects'] = r.refs()
        if t == 'NiBillboardNode' and r.v >= 0x0A010000: b['bbmode'] = r.u16()
    elif t == 'NiSkinInstance':
        b['data'] = r.ref(); b['root'] = r.ref(); b['bones'] = r.refs()
    elif t == 'NiSkinData':
        b['xf'] = r.fs(13); nb = r.u32(); b['partition'] = r.ref(); hasw = r.u8()
        b['bones'] = []
        for _ in range(nb):
            bx = {'xf': r.fs(13), 'sphere': r.fs(4)}; nv = r.u16()
            bx['w'] = [(r.u16(), r.f32()) for _ in range(nv)] if hasw else []
            b['bones'].append(bx)
    elif t == 'NiSkinPartition':
        b['parts'] = []
        for _ in range(r.u32()):
            p = {}; nv, ntri, nb, ns, nw = r.u16(), r.u16(), r.u16(), r.u16(), r.u16()
            p['bones'] = r.u16s(nb)
            h = (lambda: True) if r.v < 0x0A010000 else r.bool     # 'Has ...' flags only from 10.1
            p['vmap'] = r.u16s(nv) if h() else []
            p['weights'] = [r.fs(nw) for _ in range(nv)] if h() else []
            lens = r.u16s(ns)
            if h():
                if ns: p['strips'] = [r.u16s(L) for L in lens]
                else: p['tris'] = [r.u16s(3) for _ in range(ntri)]
            p['bidx'] = [list(r.d[r.o + k * nw:r.o + k * nw + nw]) for k in range(nv)] if r.bool() else []
            if p['bidx']: r.o += nv * nw
            p['nw'] = nw; b['parts'].append(p)
    elif t == 'NiControllerSequence':                 # 10.1.0.0 = NiSequence fields only
        b['name'] = r.string(); b['accum'] = r.string(); b['textkeys'] = r.ref()
        b['links'] = [(r.string(), r.ref()) for _ in range(r.u32())]
    elif t == 'NiMaterialColorController':
        time_ctrl(r, b)
        if r.v <= 0x0A010000: r.u16()                  # target color (flags) up to 10.1
        b['data'] = r.ref()
    elif t == 'NiPosData': keygroup(r, 3)
    elif t == 'NiTextKeyExtraData':
        b['name'] = r.string(); b['keys'] = [(r.f32(), r.string()) for _ in range(r.u32())]
    elif t in ('NiTriShape', 'NiTriStrips', 'NiParticles'):
        av_object(r, b); b['data'] = r.ref(); b['skin'] = r.ref()
        if r.bool(): r.string(); r.i32()
    elif t == 'NiTriShapeData': geom_data(r, b, False)
    elif t in ('NiPointLight', 'NiSpotLight'):          # as NiAmbient/DirectionalLight below + attenuation (+ spot)
        av_object(r, b)
        if r.v >= 0x0A010000: r.refs()            # affected nodes
        r.fs(10); r.fs(3)                          # dimmer, ambient, diffuse, specular; attenuation
        if t == 'NiSpotLight': r.fs(2)
    elif t == 'NiCamera':
        av_object(r, b)
        if r.v >= 0x0A010000: r.u16()                  # camera flags
        b['frustum'] = r.fs(6)
        if r.v >= 0x0A010000: r.bool()                 # orthographic
        r.fs(4); r.f32(); r.ref(); r.u32(); r.u32()   # viewport, LOD, scene, screen polys/textures
    elif t == 'NiTriStripsData': geom_data(r, b, True)
    elif t == 'NiZBufferProperty': obj_net(r, b); r.u16(); r.u32()
    elif t == 'NiVertexColorProperty': obj_net(r, b); r.u16(); r.u32(); r.u32()
    elif t == 'NiStencilProperty':
        obj_net(r, b)
        if r.v <= 0x0A000102: r.u16()              # flags (old files)
        r.u8(); [r.u32() for _ in range(7)]
    elif t == 'NiAlphaProperty': obj_net(r, b); b['aflags'] = r.u16(); b['thresh'] = r.u8()
    elif t == 'NiMaterialProperty':
        obj_net(r, b)
        if r.v <= 0x0A000102: r.u16()
        r.fs(3); b['diffuse'] = r.fs(3); r.fs(6); r.f32(); b['alpha'] = r.f32()
    elif t == 'NiTexturingProperty':
        obj_net(r, b)
        if r.v <= 0x0A000102: r.u16()
        r.u32(); cnt = r.u32(); b['tex'] = {}
        for slot in ('base', 'dark', 'detail', 'gloss', 'glow'):
            if r.bool(): b['tex'][slot] = texdesc(r)
        if r.bool(): b['tex']['bump'] = texdesc(r); r.fs(6)
        for k in range(4):
            if cnt > 6 + k and r.bool(): b['tex']['decal%d' % k] = texdesc(r)
        for _ in range(r.u32()):
            if r.bool(): texdesc(r); r.u32()
    elif t == 'NiSourceTexture':
        obj_net(r, b)
        if r.u8():
            b['file'] = r.string()
            if r.v >= 0x0A010000: r.ref()
        else:
            if r.v >= 0x0A010000: b['file'] = r.string()
            else: r.u8()
            r.ref()                                # pixel data ref
        r.u32(); r.u32(); r.u32(); r.u8()
    elif t in ('NiKeyframeController', 'NiVisController'):
        time_ctrl(r, b); b['data'] = r.ref()
    elif t == 'NiTextureTransformController':
        time_ctrl(r, b); r.u8(); r.u32(); r.u32(); b['data'] = r.ref()
    elif t == 'NiFloatData': keygroup(r, 1)
    elif t == 'NiVisData':
        for _ in range(r.u32()): r.f32(); r.u8()
    elif t == 'NiKeyframeData':
        n = r.u32()
        if n:
            rt = r.u32()
            if rt == 4:
                if r.v <= 0x0A010000: r.f32()            # 'order' (<= 10.1.0.0)
                [keygroup(r, 1) for _ in range(3)]
            else:
                for _ in range(n):
                    r.f32(); r.fs(4)
                    if rt == 3: r.fs(3)
        b['toff'] = []; b['trans'] = keygroup(r, 3, b['toff']); keygroup(r, 1)
    elif t == 'NiStringExtraData': b['name'] = r.string(); b['str'] = r.string()
    elif t == 'NiIntegerExtraData': b['name'] = r.string(); b['int'] = r.u32()
    elif t == 'NiBooleanExtraData': b['name'] = r.string(); b['bool'] = r.u8()
    elif t == 'NiCollisionData':
        r.i32(); r.u32()
        if r.v >= 0x0A010000: r.u32()              # collision mode
        if r.u8(): bounding_volume(r)
    elif t == 'NiSpecularProperty': obj_net(r, b); r.u16()
    elif t in ('NiAmbientLight', 'NiDirectionalLight'):
        av_object(r, b)
        if r.v >= 0x0A010000: r.refs()            # affected nodes
        r.fs(10)                                   # dimmer, ambient, diffuse, specular
    elif t == 'NiGravity': r.i32(); r.i32(); r.fs(2); r.u32(); r.fs(6)
    elif t == 'NiParticleGrowFade': r.i32(); r.i32(); r.fs(2)
    elif t == 'NiParticlesData':
        nv = geom_data(r, b, None)
        r.f32()                                    # particle radius (<=10.0.1.0)
        r.u16()                                    # num active
        if r.bool(): r.fs(nv)                      # sizes
        if r.bool(): r.fs(4 * nv)                  # rotations
    elif t == 'NiParticleSystemController':
        time_ctrl(r, b)
        r.fs(6); r.fs(3); r.fs(4); r.fs(3); r.u8(); r.fs(3); r.u16(); r.fs(3)
        r.i32(); r.u16(); r.f32(); r.u32(); r.u32(); r.u16()
        n = r.u16(); r.u16(); r.fs(10 * n)         # particles: 9 floats + 2 shorts each
        r.i32(); r.i32(); r.i32(); r.u8()
    else:
        raise ValueError('unsupported block %s at %#x' % (t, r.o))
    return b

def load(data):
    r = R(data, data.index(b'\n') + 1)
    ver = r.u32(); r.v = ver
    assert ver in (0x0A010000, 0x0A000100), hex(ver)
    if ver >= 0x0A000108: assert r.u32() == 0      # user version
    nblk = r.u32()
    types = [r.string() for _ in range(r.u16())]
    idx = r.u16s(nblk)
    r.u32()                                    # num groups (0)
    blocks = []
    for i in idx:
        r.u32()                                # a zero dword precedes every block in these files
        start = r.o; r.rp = []
        try: blocks.append(parse_block(r, types[i]))
        except Exception as e: raise ValueError('block %d %s @%#x: %s' % (len(blocks), types[i], start, e))
        blocks[-1]['_i'] = len(blocks) - 1; blocks[-1]['_raw'] = data[start:r.o]; blocks[-1]['_refs'] = [p - start for p in r.rp]
    nroots = r.u32(); roots = [r.i32() for _ in range(nroots)]
    assert r.o == len(data), 'trailing %d bytes' % (len(data) - r.o)
    return blocks, roots
