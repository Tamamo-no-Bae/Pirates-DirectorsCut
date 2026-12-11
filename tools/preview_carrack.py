"""Render carrack_build/carrack.nif (bind pose, hull decal shown instead of the flat nation colour)."""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nifview, nif
D = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'carrack_build')
bl, roots = nif.load(open(os.path.join(D, 'carrack.nif'), 'rb').read())
for b in bl:
    if b['type'] == 'NiTexturingProperty' and 'decal0' in b['tex'] and 'playercolor' in str(bl[b['tex']['base']['source']].get('file')):
        b['tex']['base'] = b['tex']['decal0']
orig = nifview.texture
nifview.texture = lambda n: orig('ship_treasure_galleon.dds' if n and n.lower() == 'ship_carrack.dds' else n)
ms = nifview.meshes(bl, roots)
for yaw, pitch, fn in ((140, 18, 'ref'), (90, 12, 'side'), (-35, 18, 'a')):
    nifview.render(ms, size=900, yaw=yaw, pitch=pitch).save(os.path.join(D, 'preview_carrack_%s.png' % fn))
print('previews in', D)
