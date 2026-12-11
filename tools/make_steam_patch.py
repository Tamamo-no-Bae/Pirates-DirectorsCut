"""Steam support for Sid Meier's Pirates: Director's Cut.
The Steam Pirates!.exe is the same v1.0.2 build 30927 as GOG's, packed with PECompact 2 inside Steam's DRM wrapper,
and linked with some read-only data / two small functions in a different order. We never unpack or modify it: the
loader DLL (tools/steam_loader) applies this patch in memory after the wrapper has unpacked the game and passed its
Steam check. Input: patched/Pirates_steamlayout.exe (build_exe.py --steam-layout: .pmod at 0x38000000, far from Steam's
image) and orig_steam/unpacked_image.bin (tools/unpack_steam.py, emulated, local reference only - never shipped).
  make_steam_patch.py  -> patched/DirectorsCut_steam.dcpatch
Format 'DCSTEAM1': u32 steam PE timestamp, u32 n; n x (u32 va, u32 len, orig[len], new[len]); u32 pmod_va, u32 len, blob.
Every address the mod uses is checked: moved items (pairs of differing code immediates GOG -> Steam) are translated,
everything else must be byte-identical in both builds (32 bytes at every referenced read-only address)."""
import os, struct, numpy as np, pefile

W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = 0x400000; PMOD = 0x38000000; PMOD_LEN = 0x20000; STEAM_TS = 0x44E1234B
# .pmod far from the image: the process heap sits right after it (0x900000 was taken). Compact working layout:
# [0, LO) = image 0x400000.., [LO, LO+PMOD_LEN) = .pmod (so nothing near 0x38000000 is ever allocated here)
LO = 0x8F1000 - B
va_of = lambda o: B + o if o < LO else PMOD + (o - LO)
G0 = pefile.PE(os.path.join(W, 'orig', 'Pirates.exe')).get_memory_mapped_image()
_p1 = pefile.PE(os.path.join(W, 'patched', 'Pirates_steamlayout.exe'))
_pm = [x for x in _p1.sections if x.Name.rstrip(b'\0') == b'.pmod'][0]
assert B + _pm.VirtualAddress == PMOD, hex(B + _pm.VirtualAddress)
G1 = _p1.get_memory_mapped_image(max_virtual_address=0x8F1000 - B)[:LO].ljust(LO, b'\0') + _pm.get_data()[:PMOD_LEN].ljust(PMOD_LEN, b'\0')
S = open(os.path.join(W, 'orig_steam', 'unpacked_image.bin'), 'rb').read()
assert len(G1) == LO + PMOD_LEN

# GOG -> Steam address map from differing code immediates
a = np.frombuffer(G0[0x1000:0x2BFC8A], np.uint8); b = np.frombuffer(S[0x1000:0x2BFC8A], np.uint8)
M, seen = {}, set()
for x in (np.flatnonzero(a != b) + 0x1000):
    if x in seen: continue
    for k in range(4):
        o = x - k; gv, sv = struct.unpack_from('<I', G0, o)[0], struct.unpack_from('<I', S, o)[0]
        if B <= gv < 0x8F4000 and B <= sv < 0x8F4000 and gv != sv:
            assert M.get(gv, sv) == sv; M[gv] = sv; seen.update(range(o, o + 4)); break

# changed bytes in the original image (skip PE headers: file-only) + the whole .pmod blob
n = 0x8F1000 - B
ch = np.flatnonzero(np.frombuffer(G0[:n], np.uint8) != np.frombuffer(G1[:n], np.uint8))
ch = ch[ch >= 0x1000]
assert all(G0[x] == S[x] for x in ch), 'a patched byte lies where the Steam build differs'
img = bytearray(G1); pos = set()
for x in ch: pos.update(range(x - 3, x + 1))
pos.update(range(LO, LO + PMOD_LEN - 3))
fixed = []
for o in sorted(pos):
    v = struct.unpack_from('<I', img, o)[0]
    if v in M:
        struct.pack_into('<I', img, o, M[v]); fixed.append((va_of(o), v, M[v]))
    if 0x6C1000 <= v < 0x717000 and v not in M:
        assert G0[v - B:v - B + 32] == S[v - B:v - B + 32], 'read-only data at %#x differs in Steam' % v
    if 0x4EDAC0 <= v < 0x4EDB50 or (img[o - 1] in (0xE8, 0xE9) and 0x4EDAC0 <= (va_of(o) + 4 + v) & 0xFFFFFFFF < 0x4EDB50):
        raise SystemExit('reference into the reordered functions at %#x' % va_of(o))
print('translated %d references:' % len(fixed), sorted(set((hex(g), hex(s)) for _, g, s in fixed)))

# records: runs of changed bytes (gaps <= 8 merged); gap bytes keep Steam's own values
runs = []
for x in ch:
    if runs and x - runs[-1][1] <= 8: runs[-1][1] = x
    else: runs.append([x, x])
recs = b''
for s0, e0 in runs:
    L = e0 - s0 + 1
    orig = S[s0:s0 + L]; new = bytearray(orig)
    for x in range(s0, s0 + L):
        if G0[x] != G1[x] or any(f[0] - B <= x < f[0] - B + 4 for f in fixed): new[x - s0] = img[x]
    recs += struct.pack('<II', B + s0, L) + orig + bytes(new)
blob = bytes(img[LO:LO + PMOD_LEN])
out = b'DCSTEAM1' + struct.pack('<II', STEAM_TS, len(runs)) + recs + struct.pack('<II', PMOD, PMOD_LEN) + blob
p = os.path.join(W, 'patched', 'DirectorsCut_steam.dcpatch'); open(p, 'wb').write(out)
# self-test: apply to the Steam image and compare with the GOG-layout build at every changed byte
t = bytearray(S[:LO]).ljust(LO, b'\0') + bytes(PMOD_LEN)
o = 16
for _ in range(len(runs)):
    va, L = struct.unpack_from('<II', out, o); o += 8
    assert t[va - B:va - B + L] == out[o:o + L]; t[va - B:va - B + L] = out[o + L:o + 2 * L]; o += 2 * L
t[LO:LO + PMOD_LEN] = blob
for x in ch: assert t[x] == img[x]
print('%s: %d records, %d bytes' % (p, len(runs), len(out)))
