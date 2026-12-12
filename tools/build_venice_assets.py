"""Build the Venice (owner 7, suffix 'ven') asset pak -> <out>/Pak9.FPK
Sources: venice/ (user flag, coat-of-arms emblems, red governor) + shipped Spanish
textures used as shape/alpha templates. Formats mirror the Spanish originals.
usage: build_venice_assets.py <work_dir> <out_dir>
"""
import sys, os, io, re, struct
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nifview, fpk_pack

work, out = sys.argv[1], sys.argv[2]
V = os.path.join(work, 'venice'); B = os.path.join(out, 'pak9_build'); os.makedirs(B, exist_ok=True)
RED = (182, 34, 44)                                 # shield red of the Venetian arms
def game(name): return Image.open(io.BytesIO(nifview.pak_read(name))).convert('RGBA')
def save(img, name, fmt):
    img.save(os.path.join(B, name), 'DDS', pixel_format=fmt); return name
files = []

# --- flags: 256 flag + four town flags (0-2 tattered with the Spanish alpha masks, 3 intact)
flag = Image.open(os.path.join(V, 'flag_venice.dds')).convert('RGBA')
files.append(save(flag, 'flag_ven.dds', 'DXT1'))
f128 = flag.resize((128, 128), Image.LANCZOS)
for k in range(4):
    t = f128.copy()
    if k < 3: t.putalpha(game('flag_spa%d.dds' % k).getchannel('A'))
    files.append(save(t, 'flag_ven%d.dds' % k, 'DXT3' if k < 3 else 'DXT1'))

# --- small map/log flag icon (32x32 DXT3, like flag_spanish.dds ...): the vanilla icon list has 7 flags and the fame
#     marker in slot 7, so Venice drew crossed swords. The Venice flag warped into the French icon's waving silhouette,
#     with the French cloth shading (its fleur-de-lis filled with the surrounding cloth level).
def _venice_icon(tmpl, fl):
    N = 128
    t = np.asarray(tmpl.resize((N, N), Image.BICUBIC)).astype(float); a = t[..., 3]; m = a > 96; rgb = t[..., :3]
    lum = rgb.mean(-1)
    hsv = np.asarray(Image.fromarray(rgb.astype(np.uint8)).convert('HSV')).astype(float); hh = hsv[..., 0] * 360 / 255
    emb = (hh > 30) & (hh < 75) & (hsv[..., 1] > 60)
    cloth = np.where(m & ~emb, lum, np.nan); fill = cloth.copy()
    with np.errstate(all='ignore'):
        for _ in range(40):
            nb = np.stack([np.roll(fill, s, ax) for ax in (0, 1) for s in (-1, 1)])
            fill = np.where(np.isnan(fill), np.nanmean(nb, 0), fill)
    fill = np.nan_to_num(fill, nan=np.nanmean(cloth))
    for _ in range(3): fill = sum(np.roll(np.roll(fill, dy, 0), dx, 1) for dy in (-1, 0, 1) for dx in (-1, 0, 1)) / 9
    shade = 1 + 0.7 * (fill / np.nanmedian(cloth[m & ~emb]) - 1)
    from PIL import ImageEnhance
    f = fl.convert('RGB').resize((N, N), Image.LANCZOS)
    f = np.asarray(ImageEnhance.Contrast(ImageEnhance.Color(f).enhance(1.9)).enhance(1.35)).astype(float)
    cols = np.where(m.any(0))[0]; x0, x1 = cols[0], cols[-1]; o = np.zeros((N, N, 3))
    for x in range(x0, x1 + 1):
        ys = np.where(m[:, x])[0]
        if len(ys) == 0: continue
        top, bot = ys[0], ys[-1]; u = int((x - x0) / max(1, x1 - x0) * (N - 1))
        for y in range(top, bot + 1): o[y, x] = f[int((y - top) / max(1, bot - top) * (N - 1)), u]
    o = np.clip(o * shade[..., None], 0, 255)
    img = Image.fromarray(np.dstack([o, a]).astype(np.uint8)).resize((32, 32), Image.LANCZOS)
    img.putalpha(tmpl.getchannel('A')); return img
files.append(save(_venice_icon(game('flag_french.dds'), flag), 'flag_venetian.dds', 'DXT3'))

# --- town flags for Indian/Jesuit major towns (the billboard picks flag_<sfx><0-3> by wealth; vanilla only has
#     flag_ind3 - a placeholder made of the 4 European flags - and no flag_mis0-3): built from the proper
#     flag_ind / flag_mis art; 0-2 tattered with the Spanish alpha masks, 3 intact (overrides the placeholder)
for sfx, src in (('inp', 'flag_ind.dds'), ('mis', 'flag_mis.dds')):
    g128 = game(src).resize((128, 128), Image.LANCZOS)
    for k in range(4):
        t = g128.copy()
        if k < 3: t.putalpha(game('flag_spa%d.dds' % k).getchannel('A'))
        files.append(save(t, 'flag_%s%d.dds' % (sfx, k), 'DXT3' if k < 3 else 'DXT1'))

# --- pennant (256x32): Spanish pennant shading, recoloured to Venetian red with its gold edging kept
pen = np.asarray(game('pennant_spa.dds')).astype(float)
lum = pen[..., :3].mean(-1, keepdims=True) / 255
hsv = np.asarray(Image.fromarray(pen[..., :3].astype(np.uint8)).convert('HSV')).astype(float)
gold = (hsv[..., 0] * 360 / 255 > 30) & (hsv[..., 0] * 360 / 255 < 70) & (hsv[..., 1] > 80)
col = np.where(gold[..., None], pen[..., :3], np.array(RED) * (0.55 + 0.9 * lum))
files.append(save(Image.fromarray(np.dstack([np.clip(col, 0, 255), pen[..., 3:]]).astype(np.uint8)), 'pennant_ven.dds', 'DXT1'))

# --- ship livery
files.append(save(Image.new('RGBA', (4, 4), RED + (255,)), 'ship_playercolor_ven.dds', 'DXT1'))
files.append(save(Image.open(os.path.join(V, 'ship_sail_emblem_lrg_ven.png')).convert('RGBA'), 'ship_sail_emblem_lrg_ven.dds', 'DXT3'))
files.append(save(Image.open(os.path.join(V, 'ship_sail_emblem_sml_ven.png')).convert('RGBA'), 'ship_sail_emblem_sml_ven.dds', 'DXT3'))
# crew: Spanish crew sheet with the yellow clothing recoloured to red
cr = game('ship_crewman_spa.dds'); a = np.asarray(cr).astype(float)
hsv = np.asarray(cr.convert('RGB').convert('HSV')).astype(float); h = hsv[..., 0] * 360 / 255
yel = (h > 35) & (h < 70) & (hsv[..., 1] > 90)
v = hsv[..., 2:3] / 255
rgb = np.where(yel[..., None], np.array(RED) * (0.35 + 0.9 * v), a[..., :3])
files.append(save(Image.fromarray(np.dstack([np.clip(rgb, 0, 255), a[..., 3:]]).astype(np.uint8)), 'ship_crewman_ven.dds', 'DXT1'))

# --- governor skin (bearded French governor, red coat) -> swapped in for gov_f_1.dds
files.append(save(Image.open(os.path.join(V, 'gov_ven_red.png')).convert('RGBA'), 'gov_ven.dds', 'DXT1'))

# --- player uniforms PC_<rank>_V.dds: English red uniforms shifted to a deep, cooler Venetian
#     crimson (hue ~348 deg, darker) so they read differently from the English orange-red; gold trim kept
for rank in ('grunt', 'captain', 'major', 'colonel', 'admiral', 'baron', 'count', 'marquis', 'duke'):
    u = game('pc_%s_e.dds' % rank); a = np.asarray(u).astype(float)
    hsv = np.asarray(u.convert('RGB').convert('HSV')).astype(float)
    h = hsv[..., 0] * 360 / 255; s_ = hsv[..., 1]
    red = ((h < 16) | (h > 340)) & (s_ > 90)
    w = np.clip((s_ - 90) / 40, 0, 1) * red                       # soft edge
    new = hsv.copy(); new[..., 0] = np.where(red, 348 / 360 * 255, hsv[..., 0])
    new[..., 2] = np.where(red, hsv[..., 2] * 0.78, hsv[..., 2])
    rgb = np.asarray(Image.fromarray(new.astype(np.uint8), 'HSV').convert('RGB')).astype(float)
    rgb = a[..., :3] * (1 - w[..., None]) + rgb * w[..., None]
    files.append(save(Image.fromarray(np.dstack([np.clip(rgb, 0, 255), a[..., 3:]]).astype(np.uint8)), 'pc_%s_v.dds' % rank, 'DXT3'))

# --- text: Text.INI copy with Venetian names (exe loads 'Txtv.INI' instead of 'Text.INI')
t = open(os.path.join(work, 'extracted_text', 'text.ini'), 'rb').read().decode('latin1')
def set_list(t, sec, idx, val):
    m = re.search(r'\[%s\]\r?\n(?:[^\[]*?)(?=\r?\n\r?\n|\Z)' % re.escape(sec), t)
    block = m.group(0); lines = block.split('\r\n') if '\r\n' in block else block.split('\n')
    vals = [i for i, l in enumerate(lines) if l.startswith('Value = ')]
    nl = '\r\n' if '\r\n' in block else '\n'
    if idx < len(vals): lines[vals[idx]] = 'Value = ' + val
    else:
        while len(vals) < idx: lines.insert(vals[-1] + 1, 'Value = ?'); vals.append(vals[-1] + 1)
        lines.insert(vals[-1] + 1, 'Value = ' + val)
    return t[:m.start()] + nl.join(lines) + t[m.end():]
t = set_list(t, 'NATIONALITY', 7, 'Venetian')
t = set_list(t, 'ANATIONALITY', 7, 'a Venetian')
for i, n in ((5, 'Indians'), (6, 'Jesuits'), (7, 'Venice')): t = set_list(t, 'NATION', i, n)
t = set_list(t, 'SHIPTYPE', 27, 'Carrack')                     # ship type 27 (patch_venice_tables.py 'carrack')
t = set_list(t, 'UPGRADE', 8, 'Boarding Platform')                # upgrade 8 (patch_venice_tables 'boarding_platform')
t = set_list(t, 'UPGRADED', 8, 'board enemy ships more easily')
open(os.path.join(B, 'txtv.ini'), 'wb').write(t.encode('latin1')); files.append('txtv.ini')

# --- Captain's Log relation flags flag_<war|treaty>_<sfx>_<left|right> for pir/ind/mis/ven (vanilla: s/e/f/d only)
import make_relation_flags as mrf
for sfx, src in (('pir', 'flag_pir.dds'), ('ind', 'flag_ind.dds'), ('mis', 'flag_mis.dds'),
                 ('ven', os.path.join(V, 'flag_venice.dds'))):
    fl = mrf.load(src)
    for variant in ('war', 'treaty'):
        for side in ('left', 'right'):
            n = 'flag_%s_%s_%s.dds' % (variant, sfx, side)
            mrf.make(variant, side, fl).save(os.path.join(B, n), 'DDS', pixel_format='DXT3'); files.append(n)

# --- large Indian port map model (design_indian_port/a4.json; owner-5 model slot, see patch_venice_tables.py)
import json, nif_build
import struct as _st, nif as _nif
def _alpha_test(data, thr=128):
    """every NiAlphaProperty: alpha test on, GREATER, threshold >= thr. The copied town base / trees / ruin plants
    blended without a test (or with threshold 0), so fully transparent pixels still wrote depth: an invisible lid that
    hid the walking-ashore terrain behind the shore fade, and flickering flat plants (2026-11-24)."""
    bl, _r = _nif.load(data); out = bytearray(data); cur = 0
    for b in bl:
        at = bytes(out).index(b['_raw'], cur); cur = at + len(b['_raw'])
        if b['type'] != 'NiAlphaProperty': continue
        o = at + 4 + _st.unpack_from('<I', out, at)[0]; o += 4 + 4 * _st.unpack_from('<I', out, o)[0] + 4
        f = _st.unpack_from('<H', out, o)[0]; _st.pack_into('<H', out, o, (f & ~0x1C00) | 0x0200 | (4 << 10))
        out[o + 2] = max(out[o + 2], thr)
    return bytes(out)
open(os.path.join(B, 'nav_ind_lrg.nif'), 'wb').write(_alpha_test(nif_build.build(json.load(open(os.path.join(work, 'design_indian_port', 'a4.json'))))))
files.append('nav_ind_lrg.nif')

# --- Piratepedia: Venice entry (exe loads 'opediv_enu.txt' instead of 'opedia_enu.txt', patch_venice.py) shown with
# a Venetian governor model: gov_ven_govm.nif = gov_f_govm.nif with its one texture gov_f_1.dds -> gov_ven.dds,
# gov_ven_govm.kfm = gov_f_govm.kfm pointing at it (same French governor clips).
import struct as _st, nif as _nif
CRLF = '\r\n'
VENICE_PEDIA = CRLF.join([
    '%Venice',
    '#gov_ven_govm.kfm,195,300, 0, 29, 0, 39000, 0, 2, 0, 1020',
    'The Most Serene Republic of Venice is a major Mediterranean naval power based in the city of Venice, on the '
    'Adriatic Sea. Historically, Venice never made it to the New World; its focus was on containing the expanding '
    'Ottoman Empire. Venice controlled the spice trade from the East, but when <L:spain>Spain</L> and Portugal found '
    'alternative routes to acquire pepper, Venice entered a period of stagnation and lost its status as a world power. '
    'Had it gained a foothold in the New World, things might have turned out differently.',
    '',
    'Venice has no ports in the New World, but that can change: Venice can become a colonial power if you so please.',
    '', ''])
ped = nifview.pak_read('opedia_enu.txt').decode('utf-16')
k = ped.index('%Jesuits')
ped = ped[:k] + VENICE_PEDIA + ped[k:]
# restored land unit (exe 'land_armies'): the shipped but unused pedia_landbattle_artillery.dds picture
ARTY_PEDIA = CRLF.join(['%Artillery Units', '#pedia_landbattle_artillery.dds, 0, 0, 256, 256, 75',
    'In <L:land battles>land battles</L>, larger garrisons may deploy artillery units: light field guns served by trained '
    'gunners. Artillery can fire at enemy units up to eight spaces away, but the guns move only one space per turn and their '
    'crews are almost helpless in <L:close combat>close combat</L>. Rush them before they can do too much damage.', '', ''])
k = ped.index('%Axemen Units')
ped = ped[:k] + ARTY_PEDIA + ped[k:]
# restored shipwright upgrade 8: entry + bullet in the Ship Enhancements overview
BP_PEDIA = CRLF.join(['%Boarding Platform',
    'A raised platform with grappling irons along the rail lets a boarding party cross over the moment the ships touch. '
    'When you <L:boarding>board</L> an enemy ship, its defenders are thinned by your first rush and you start the '
    '<L:duel>sword fight</L> a step closer to victory.', '', ''])
k = ped.index(';End Ship Enhancements List')
ped = ped[:k] + BP_PEDIA + ped[k:]
k = ped.index('<C:Blue>Ship upgrades:</C>')
k = ped.index(CRLF + CRLF, k)
ped = ped[:k] + CRLF + '      * <L:Boarding Platform>Boarding platform</L>' + ped[k:]
# Bermuda (major Pirate town in slot 44): town entry, text by the user (grammar/date edited), no picture yet
BERMUDA_PEDIA = CRLF.join(['%Bermuda',
    'Original Nationality: <L:england>English</L>',
    'Location: 32 degrees N, 65 degrees W', '',
    'Description: Bermuda is a small town first settled by the English in 1609, when colonists bound for the young '
    'colony at Jamestown were stranded on the island. It was meant to be a temporary settlement before they moved on to '
    'Jamestown, but when the settlers heard of the true condition of that colony, they rebelled and tried to remain. '
    'The rebellion was harshly put down, and Bermuda became a prison colony.', '',
    'The present state of the Bermuda colony is unknown; it is possible that the entire colony has revolted and is now '
    'ruled by the lawless.', '', ''])
k = ped.index('%Campeche\r\n')
ped = ped[:k] + BERMUDA_PEDIA + ped[k:]
open(os.path.join(B, 'opediv_enu.txt'), 'wb').write(ped.encode('utf-16')); files.append('opediv_enu.txt')
_g = nifview.pak_read('gov_f_govm.nif'); _bl, _roots = _nif.load(_g)
_raws = [b['_raw'] for b in _bl]
for b in _bl:
    if b['type'] == 'NiSourceTexture' and b.get('file') == 'gov_f_1.dds':
        r = b['_raw']; n0 = _st.unpack_from('<I', r, 0)[0]
        _raws[b['_i']] = (r[:4 + n0] + _st.pack('<Ii', 0, -1) + bytes([1]) + _st.pack('<I', 11) + b'gov_ven.dds'
                          + _st.pack('<i', -1) + r[-13:])
_types = []
for b in _bl:
    if b['type'] not in _types: _types.append(b['type'])
_h = _g[:_g.index(bytes([10])) + 1]
_f = _h + _st.pack('<III', 0x0A010000, 0, len(_bl)) + _st.pack('<H', len(_types))
_f += b''.join(_st.pack('<I', len(t)) + t.encode() for t in _types) + b''.join(_st.pack('<H', _types.index(b['type'])) for b in _bl)
_f += _st.pack('<I', 0) + b''.join(_st.pack('<I', 0) + r for r in _raws) + _st.pack('<I', len(_roots)) + b''.join(_st.pack('<i', r) for r in _roots)
_nif.load(_f)
open(os.path.join(B, 'gov_ven_govm.nif'), 'wb').write(_f)
_k = nifview.pak_read('gov_f_govm.kfm').decode('latin1').replace('MODEL#gov_f_govm.nif#', 'MODEL#gov_ven_govm.nif#')
open(os.path.join(B, 'gov_ven_govm.kfm'), 'wb').write(_k.encode('latin1')); files += ['gov_ven_govm.nif', 'gov_ven_govm.kfm']


# --- Venetian Carrack ship actor (tools/build_carrack.py: early show galleon on the treasure galleon skeleton)
import subprocess
subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'build_carrack.py'), B], check=True)
subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'build_carrack_furled.py'), B], check=True)
files += ['carrack.nif', 'carrack.kfm', 'carrack-lowend.kfm', 'ship_carrack.dds', 'ship_carrack_copper.dds', 'carrack_furled.nif']

# --- extra evil-foreigner skins (patch_venice_tables EVIL_POOL / MZ_POOL): the purple coat of a base skin hue-shifted;
#     nif = base nif with its texture renamed (same length), kfms = every base kfm with MODEL -> new nif (animations stay)
#     base 1 (s01, dark curls) for the information villains, base 4 (s04, Mendoza's grey hair) for the kidnappers
VILLAIN_SKINS = [  # new skin, base skin, hue, sat x, val x
    (5, 1, 24, 1.15, 1.35), (6, 1, 218, 1.0, 1.25), (7, 1, 130, 0.9, 1.05), (8, 1, 270, 0.12, 0.6),
    (9, 1, 32, 0.55, 1.35), (10, 1, 178, 0.85, 0.95), (11, 1, 45, 0.12, 1.9), (12, 1, 200, 0.55, 1.6),
    (13, 1, 48, 0.95, 1.6), (14, 1, 12, 1.0, 1.05),
    (15, 4, 140, 1.7, 0.95), (16, 4, 356, 2.3, 1.15), (17, 4, 225, 1.9, 0.85), (18, 4, 192, 1.7, 1.35),
    (19, 4, 45, 0.12, 1.8), (20, 4, 26, 2.4, 1.5), (21, 4, 28, 1.9, 1.0)]
_FPK = [l.split('	')[1].strip() for l in open(os.path.join(work, 'fpklist.txt')) if l.count('	') >= 2]
def _kfms_of(base):
    pre = 'evil_foreigner_s%02d' % base
    return sorted(set(n for n in _FPK if n.lower().startswith(pre) and n.lower().endswith('.kfm')))
def _vshift(img, hue, sat=1.0, val=1.0):
    a = np.asarray(img).astype(float)
    hsv = np.asarray(img.convert('RGB').convert('HSV')).astype(float); h = hsv[..., 0] * 360 / 255
    m = ((h > 250) & (h < 330) & (hsv[..., 1] > 50)).astype(float)
    new = hsv.copy(); new[..., 0] = np.where(m > 0, hue / 360 * 255, hsv[..., 0])
    new[..., 1] = np.where(m > 0, np.clip(hsv[..., 1] * sat, 0, 255), hsv[..., 1])
    new[..., 2] = np.where(m > 0, np.clip(hsv[..., 2] * val, 0, 255), hsv[..., 2])
    rgb = np.asarray(Image.fromarray(new.astype(np.uint8), 'HSV').convert('RGB')).astype(float)
    return Image.fromarray(np.dstack([np.clip(rgb, 0, 255), a[..., 3:]]).astype(np.uint8))
for _n, _b, _hue, _sat, _val in VILLAIN_SKINS:
    files.append(save(_vshift(game('evil_foreign_s%d.dds' % _b), _hue, _sat, _val), 'evil_foreign_s%d.dds' % _n, 'DXT1'))
    files.append(save(_vshift(game('evilforeigner%02d_128.dds' % _b), _hue, _sat, _val), 'evilforeigner%02d_128.dds' % _n, 'DXT3'))
    _tb, _tn = b'evil_foreign_s%d.dds' % _b, b'evil_foreign_s%d.dds' % _n
    _nb = nifview.pak_read('evil_foreigner_s%02d.nif' % _b); assert _nb.count(_tb) == 1
    if len(_tn) != len(_tb):                        # s1x: one char longer -> length-prefixed string in the nif
        k = _nb.index(_tb); assert struct.unpack_from('<I', _nb, k - 4)[0] == len(_tb)
        _nb = _nb[:k - 4] + struct.pack('<I', len(_tn)) + _tn + _nb[k + len(_tb):]
    else:
        _nb = _nb.replace(_tb, _tn)
    open(os.path.join(B, 'evil_foreigner_s%02d.nif' % _n), 'wb').write(_nb); files.append('evil_foreigner_s%02d.nif' % _n)
    for _k in _kfms_of(_b):
        _t = nifview.pak_read(_k).decode('latin1')
        _t2 = re.sub(r'MODEL#evil_foreigner_s%02d\.nif#' % _b, 'MODEL#evil_foreigner_s%02d.nif#' % _n, _t, flags=re.I)
        assert _t2 != _t, _k
        _o = re.sub(r'(?i)evil_foreigner_s%02d' % _b, 'evil_foreigner_s%02d' % _n, _k)
        open(os.path.join(B, _o), 'wb').write(_t2.encode('latin1')); files.append(_o)

# --- Venetian governor's daughters daug_<look>_v<n>(.dds/_icon.dds), from the French sets (exe: 0x482D3A / 0x457122):
#     blue/violet cloth -> Venetian crimson (as the uniforms); hair -> Titian red-gold ('biondo veneziano'); skin paler
#     (porcelain); eyes (iris sheet at x150-235,y415-495) warm hazel; on the full sheets a light blush, plus a beauty mark on the beautiful ones.
def _hsv_arrays(img):
    a = np.asarray(img).astype(float) / 255
    rgb = a[..., :3]; mx, mn = rgb.max(-1), rgb.min(-1); d = np.maximum(mx - mn, 1e-6)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    h = np.where(mx == r, ((g - b) / d) % 6, np.where(mx == g, (b - r) / d + 2, (r - g) / d + 4)) * 60
    s = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-6), 0)
    return a, rgb, h, s, mx
def _from_hsv(h, s, v):
    import colorsys
    f = np.vectorize(colorsys.hsv_to_rgb, otypes=[float, float, float])
    return np.dstack(f(h / 360.0, s, v))
def _venetian_daughter(img, icon, mark=False):
    a, rgb, h, s, v = _hsv_arrays(img); H, W = v.shape; yy = np.arange(H)[:, None] / H + 0 * v; xx = np.arange(W)[None, :] / W + 0 * v
    out = rgb.copy()
    cloth = np.clip((s - (0.08 if icon else 0.18)) / (0.06 if icon else 0.14), 0, 1) * ((h > 195) & (h < 320))
    X, Y = xx * W, yy * H
    if icon:
        hair = (h > 8) & (h < 48) & (v < 0.34) & (s > 0.22)
    else:                                                            # head sheet: hair band minus the face
        zone = ((X > 165) & (Y > 62) & (Y < 250)) | ((X > 360) & (Y < 64))
        face = (((X - 345) / 68) ** 2 + ((Y - 192) / 50) ** 2 < 1) | ((X > 265) & (X < 430) & (Y > 205))
        hair = zone & ~face & (v < 0.58) & ~((h > 4) & (h < 38) & (s > 0.15) & (v >= 0.5))
    skin = (h > 4) & (h < 38) & (s > 0.15) & (s < 0.86) & (v >= 0.22) & ~hair
    eye = np.zeros_like(v, bool)
    if not icon: eye = (xx > 150 / 512) & (xx < 235 / 512) & (yy > 415 / 512) & (yy < 495 / 512) & (s > 0.18) & ((h > 60) & (h < 260))
    nh, ns, nv = h.copy(), s.copy(), v.copy()
    nh = np.where(cloth > 0, 348, nh); nv = np.where(cloth > 0, v * 0.85, nv); ns = np.where(cloth > 0, np.maximum(s, 0.5), ns)
    lum = np.clip(v / 0.55, 0, 1) ** 0.8                             # hair: dark brown -> copper / red-gold
    nh = np.where(hair, 16 + 14 * lum, nh); ns = np.where(hair, 0.70 - 0.12 * lum, ns); nv = np.where(hair, 0.16 + 0.72 * lum, nv)
    ns = np.where(skin, s * 0.74, ns); nv = np.where(skin, np.minimum(1, v * 1.05 + 0.02), nv)
    nh = np.where(eye, 32, nh); ns = np.where(eye, np.minimum(s, 0.6), ns); nv = np.where(eye, v * 0.8, nv)
    new = _from_hsv(nh, ns, nv)
    w = np.where(cloth > 0, cloth, (hair | skin | eye).astype(float))
    out = out * (1 - w[..., None]) + new * w[..., None]
    if not icon:                                                     # face: blush + beauty mark (sheet coords)
        for cx in (312, 376):
            m = np.exp(-(((xx * W - cx) ** 2) + ((yy * H - 188) ** 2)) / (2 * 11 ** 2)) * 0.16 * skin
            out = out * (1 - m[..., None]) + np.array([0.85, 0.35, 0.38]) * m[..., None]
        if mark:                                                     # beauty mark: the beautiful daughters only
            bm = ((xx * W - 362) ** 2 + (yy * H - 206) ** 2) <= 2.2 ** 2
            out[bm] = np.array([0.16, 0.08, 0.06])
    return Image.fromarray((np.dstack([np.clip(out, 0, 1), a[..., 3:]]) * 255).astype(np.uint8))
for _look in ('plain', 'attr', 'beau'):
    for _k in (1, 2):
        for _sfx in ('', '_icon'):
            _src = 'daug_%s_f%d%s.dds' % (_look, _k, _sfx)
            _fmt = nifview.pak_read(_src)[84:88].decode()
            files.append(save(_venetian_daughter(game(_src), _sfx == '_icon', _look == 'beau'), 'daug_%s_v%d%s.dds' % (_look, _k, _sfx), _fmt))

# --- land battle armies for Venice ('v', from the French models: blue -> crimson) and the Jesuits ('j', from the
#     Spanish models: red -> sky blue). The exe now loads <musk|cav|art|land_battle_cpt_grd>_<letter>.kfm by the
#     defending town's owner (patch_venice_tables 'land_armies'). nif = base nif with its textures renamed (same length),
#     kfm = base kfm with MODEL -> new nif (animations stay the base ones).
def _armyshift(img, hlo, hhi, smin, hue, sat, val):
    a = np.asarray(img).astype(float)
    hsv = np.asarray(img.convert('RGB').convert('HSV')).astype(float); h = hsv[..., 0] * 360 / 255
    inr = ((h >= hlo) & (h <= hhi)) if hlo <= hhi else ((h >= hlo) | (h <= hhi))
    m = np.clip((hsv[..., 1] - smin) / 30, 0, 1) * inr
    new = hsv.copy(); new[..., 0] = np.where(m > 0, hue / 360 * 255, hsv[..., 0])
    new[..., 1] = np.where(m > 0, np.clip(hsv[..., 1] * sat, 0, 255), hsv[..., 1])
    new[..., 2] = np.where(m > 0, np.clip(hsv[..., 2] * val, 0, 255), hsv[..., 2])
    rgb = np.asarray(Image.fromarray(new.astype(np.uint8), 'HSV').convert('RGB')).astype(float)
    rgb = a[..., :3] * (1 - m[..., None]) + rgb * m[..., None]
    return Image.fromarray(np.dstack([np.clip(rgb, 0, 255), a[..., 3:]]).astype(np.uint8))
ARMIES = (('v', 'f', (200, 260, 90, 348, 1.0, 0.82)),      # French blue -> Venetian crimson
          ('j', 's', (338, 4, 125, 200, 0.62, 1.45)))      # Spanish red -> Jesuit sky blue (narrow: skin is ~10-25)
for _new, _base, _p in ARMIES:
    for _tex in ('%s_army_master.dds' % _base.upper(), 'artillery_cannon_%s.dds' % _base, 'land_battle_cpt_grd_%s.dds' % _base):
        _out = _tex.replace('%s_army' % _base.upper(), '%s_army' % _new.upper()).replace('_%s.dds' % _base, '_%s.dds' % _new)
        _pp = _p
        if _new == 'j' and _tex.startswith('artillery_cannon'):    # orange-red carriage, no skin on this sheet
            _pp = (330, 22, 100, 200, 0.62, 1.45)
        files.append(save(_armyshift(game(_tex), *_pp), _out, 'DXT1'))
    for _m in ('musk', 'cav', 'art', 'land_battle_cpt_grd'):
        _nb = nifview.pak_read('%s_%s.nif' % (_m, _base))
        for _a, _b in ((b'%s_army_master.dds' % _base.upper().encode(), b'%s_army_master.dds' % _new.upper().encode()),
                       (b'artillery_cannon_%s.dds' % _base.encode(), b'artillery_cannon_%s.dds' % _new.encode()),
                       (b'land_battle_cpt_grd_%s.dds' % _base.encode(), b'land_battle_cpt_grd_%s.dds' % _new.encode())):
            _nb = _nb.replace(_a, _b)
        assert (b'%s_army_master' % _base.upper().encode()) not in _nb
        open(os.path.join(B, '%s_%s.nif' % (_m, _new)), 'wb').write(_nb); files.append('%s_%s.nif' % (_m, _new))
        _t = nifview.pak_read('%s_%s.kfm' % (_m, _base)).decode('latin1')
        _t2 = re.sub(r'MODEL#%s_%s\.nif#' % (_m, _base), 'MODEL#%s_%s.nif#' % (_m, _new), _t, flags=re.I); assert _t2 != _t
        open(os.path.join(B, '%s_%s.kfm' % (_m, _new)), 'wb').write(_t2.encode('latin1')); files.append('%s_%s.kfm' % (_m, _new))

# --- unused pirate_captain actor as the leader of major Pirate towns (exe 'haven_captain'). He SITS at the desk like the
#     famous pirates: the captain only has standing clips, so he gets the first mate's seated clips (pir_hav_idle/talk/
#     fidget02, whose text keys drive the matching sounds), retargeted. Same Bip01 biped bone names, but the first mate's
#     skeleton hangs under Dummy02 (rotation +90 deg about X) while the captain's hangs under the scene root -> the
#     'Bip01 NonAccum' track is baked with that rotation (q' = qM*q, t' = (x, -z, y)); tracks for bones the captain lacks
#     (face, ponytail) are dropped from the sequence; the knife tracks drive the knife added by captain_dagger.py. Standing variants (2026-11-24, FINDINGS) looked odd.
import nif as _nf
_SQ = 0.70710678
def _qmul(a, b):
    w1, x1, y1, z1 = a; w2, x2, y2, z2 = b
    return (w1*w2 - x1*x2 - y1*y2 - z1*z2, w1*x2 + x1*w2 + y1*z2 - z1*y2,
            w1*y2 - x1*z2 + y1*w2 + z1*x2, w1*z2 + x1*y2 - y1*x2 + z1*w2)
def _retarget_kf(src, keep):
    data = bytearray(nifview.pak_read(src)); bl, _r = _nf.load(bytes(data))
    seq = [b for b in bl if b['type'] == 'NiControllerSequence'][0]
    kd = bl[bl[dict(seq['links'])['Bip01 NonAccum']]['data']]
    raw = bytearray(kd['_raw']); at = bytes(data).index(kd['_raw']); o = 0
    n = struct.unpack_from('<I', raw, o)[0]; o += 4
    if n:
        rt = struct.unpack_from('<I', raw, o)[0]; o += 4
        assert rt in (1, 2, 3), rt
        for _ in range(n):
            q = struct.unpack_from('<4f', raw, o + 4); struct.pack_into('<4f', raw, o + 4, *_qmul((_SQ, _SQ, 0, 0), q))
            o += 20 + (12 if rt == 3 else 0)
    n = struct.unpack_from('<I', raw, o)[0]; o += 4
    if n:
        it = struct.unpack_from('<I', raw, o)[0]; o += 4
        step = 16 + (24 if it == 2 else 12 if it == 3 else 0)
        for _ in range(n):
            x, y, z = struct.unpack_from('<3f', raw, o + 4); struct.pack_into('<3f', raw, o + 4, x, -z, y)
            if it == 2:
                for k in (16, 28):
                    x, y, z = struct.unpack_from('<3f', raw, o + k); struct.pack_into('<3f', raw, o + k, x, -z, y)
            o += step
    data[at:at + len(raw)] = raw
    sr = seq['_raw']; sat = bytes(data).index(sr); s = 0
    def _str(p): l = struct.unpack_from('<I', sr, p)[0]; return p + 4 + l
    s = _str(s); s = _str(s); s += 4                        # name, accum root, text keys ref
    head = sr[:s]; links = [(nm, ref) for nm, ref in seq['links'] if nm in keep]
    body = struct.pack('<I', len(links)) + b''.join(struct.pack('<I', len(nm)) + nm.encode() + struct.pack('<i', ref)
                                                     for nm, ref in links)
    return bytes(data[:sat]) + head + body + bytes(data[sat + len(sr):])
_capbones = set(x.decode() for x in re.findall(rb'Bip01[A-Za-z0-9 ]*', nifview.pak_read('pirate_captain.nif'))) | {'dagger_hand', 'dagger_table'}
# his own copy of the model with the first mate's knife (hand + table) added (tools/captain_dagger.py)
import captain_dagger
open(os.path.join(B, 'pirate_haven_captain.nif'), 'wb').write(captain_dagger.build()); files.append('pirate_haven_captain.nif')
_ck = [';Gamebryo KFM File Version 1.0', '', 'DEFAULTPATHS#1#', 'DEFAULTNIFPATH#NULL#', 'DEFAULTKFPATH#NULL#',
       'MODEL#pirate_haven_captain.nif#Bip01#', '']
for _ev, _clip in ((0, 'pir_hav_idle'), (1, 'pir_hav_talk'), (3, 'pir_hav_fidget02')):
    _out = 'pirate_haven_captain_%s.kf' % _clip
    open(os.path.join(B, _out), 'wb').write(_retarget_kf('pirate_haven_first_mate_%s.kf' % _clip, _capbones))
    _nf.load(open(os.path.join(B, _out), 'rb').read()); files.append(_out)
    _ck.append('ANIMATION#EVENTCODE %d#%s#%s#INDEX 0#' % (_ev, _clip, _out))
_ck += ['', 'END_KFM_FILE', '']
open(os.path.join(B, 'pirate_haven_captain.kfm'), 'wb').write('\r\n'.join(_ck).encode('latin1')); files.append('pirate_haven_captain.kfm')

# --- Boarding Platform shipwright button (2026-11-24). The offer row shows a 3D button model per upgrade
#     (FUN_004D93F0: button_<upgrade>.kfm, switch on 1 << upgrade; anything above 64 fell to button_bronzeCannon).
#     button_boardingplatform = button_chainshot.nif with its icon atlas renamed (same length) to
#     shipWrightButtons_IconP.dds: a copy of shipWrightButtons_Icons.dds whose chain-shot cell (col 3, row 1) holds the
#     cut upgrade_boardingplatform.dds icon (own alpha, cream glow faded). Animations = the chain-shot clips.
#     Exe side: patch_venice_tables.py 'bp_button' (default case: upgrade 8 -> this kfm).
_src = game('upgrade_boardingplatform.dds')
_a = np.asarray(_src).astype(float) / 255
_lum = _a[..., :3].mean(-1)
_a[..., 3] *= 1 - 0.85 * np.clip((_lum - 0.62) / 0.2, 0, 1)        # fade the bright cream glow
_icon = Image.fromarray((_a * 255).astype(np.uint8)).resize((84, 84), Image.LANCZOS)
_atl = game('shipWrightButtons_Icons.dds')
_atl.paste(Image.new('RGBA', (128, 128), (0, 0, 0, 0)), (384, 128))
_atl.alpha_composite(_icon, (384 + 22, 128 + 22))
files.append(save(_atl, 'shipWrightButtons_IconP.dds', 'DXT5'))
_nb = nifview.pak_read('button_chainshot.nif')
assert _nb.count(b'shipWrightButtons_Icons.dds') == 1
open(os.path.join(B, 'button_boardingplatform.nif'), 'wb').write(_nb.replace(b'shipWrightButtons_Icons.dds', b'shipWrightButtons_IconP.dds'))
files.append('button_boardingplatform.nif')
_t = nifview.pak_read('button_chainshot.kfm').decode('latin1')
_t2 = _t.replace('MODEL#button_chainshot.nif#', 'MODEL#button_boardingplatform.nif#'); assert _t2 != _t
open(os.path.join(B, 'button_boardingplatform.kfm'), 'wb').write(_t2.encode('latin1')); files.append('button_boardingplatform.kfm')

fpk_pack.pack(os.path.join(out, 'Pak9.FPK'), [os.path.join(B, f) for f in files])
print('Pak9.FPK:', ', '.join(files))
