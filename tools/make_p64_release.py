"""Pack the Pirates64 Director's Cut zips into Pirates64_release/:
  Pirates64_DirectorsCut_<label>.zip      player build: upstream's staged file set (Pirates64/release/Pirates64,
                                          made by `python tools/package/package.py --no-build -d` in Pirates64)
                                          + the 48 Director's Cut asset files + DirectorsCut_readme.txt
  Pirates64_DirectorsCut_src_<label>.zip  source tree (git tracked + untracked, minus third_party/dist/idb/build)
                                          + DirectorsCut.patch against upstream 3f723c5 + README.txt
usage: make_p64_release.py <label> [--replace]   (--replace only for an unreleased label; old zips are copied to
                                                   Pirates64_release_prev/ first)"""
import os, sys, shutil, subprocess, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
P64 = os.path.join(ROOT, 'Pirates64'); OUT = os.path.join(ROOT, 'Pirates64_release')
GAME = r"C:\Games\Sid Meier's Pirates"; BASE = '3f723c5'
label = sys.argv[1]; replace = '--replace' in sys.argv
player = os.path.join(OUT, 'Pirates64_DirectorsCut_%s.zip' % label)
source = os.path.join(OUT, 'Pirates64_DirectorsCut_src_%s.zip' % label)
for z in (player, source):
    if os.path.exists(z):
        assert replace, '%s exists (released zips are frozen; --replace only if unreleased)' % z
        prev = os.path.join(ROOT, 'Pirates64_release_prev'); os.makedirs(prev, exist_ok=True)
        shutil.copy2(z, prev); os.remove(z)
# assets: the same new files the 2004 release installs
A = os.path.join(GAME, 'Assets'); assets = ['Pak9.FPK']
mus = r'Sounds\carib\music'
for f in sorted(os.listdir(os.path.join(A, mus))):
    stem, num = f.rsplit('-', 1)[0], f.rsplit('-', 1)[-1].split('.')[0]
    if stem in ('TownMain', 'TownTavern', 'TownMerchant', 'TownGovMansion', 'TownShipwright') and \
       (num in ('015', '016', '017') or (num in ('005', '006') and stem != 'TownMain')):
        assets.append(os.path.join(mus, f))
sp = r'Sounds\Governor\Speech'
assets += [os.path.join(sp, f) for f in sorted(os.listdir(os.path.join(A, sp))) if f.startswith('Gov') and f.endswith('-007.wav')]
assert len(assets) == 48, len(assets)
stage = os.path.join(P64, 'release', 'Pirates64')
assert os.path.exists(os.path.join(stage, 'pirates64.exe')), 'stage first: python tools/package/package.py --no-build -d'
assert b'VillainPools' in open(os.path.join(stage, 'pirates64.exe'), 'rb').read(), 'staged exe is not the DC build'
readme = open(os.path.join(HERE, 'p64_readme_player.txt')).read().replace('TEST BUILD 2026-12-11', 'TEST BUILD ' + label)
readme += 'Files added to Assets\n' + ''.join('  Assets\\%s\n' % a for a in assets)
with zipfile.ZipFile(player, 'w', zipfile.ZIP_DEFLATED) as z:
    for dp, dn, fn in os.walk(stage):
        for f in fn:
            z.write(os.path.join(dp, f), os.path.relpath(os.path.join(dp, f), stage))
    for a in assets:
        z.write(os.path.join(A, a), os.path.join('Assets', a))
    z.writestr('DirectorsCut_readme.txt', readme.replace('\n', '\r\n'))
# source
git = lambda *a: subprocess.run(['git', '-C', P64] + list(a), capture_output=True, check=True).stdout
git('add', '-N', 'src/dc')
patch = git('diff', BASE, '--binary')
git('reset', '-q', 'src/dc')
files = [f for f in git('ls-files', '-co', '--exclude-standard').decode().splitlines() if f]
skip = {'third_party', 'dist', 'pirates.idb', '.claude', 'build', 'release'}
with zipfile.ZipFile(source, 'w', zipfile.ZIP_DEFLATED) as z:
    z.writestr('README.txt', open(os.path.join(HERE, 'p64_readme_src.txt')).read().replace('(2026-12-11)', '(%s)' % label).replace('\n', '\r\n'))
    z.writestr('DirectorsCut.patch', patch)
    for f in files:
        p = os.path.join(P64, f)
        if f.split('/')[0] in skip or f.endswith(('.orig', '.bak')) or not os.path.isfile(p): continue
        z.write(p, 'pirates64/' + f)
for zp in (player, source):
    z = zipfile.ZipFile(zp); assert z.testzip() is None
    print(zp, len(z.namelist()), 'files', os.path.getsize(zp) // 1048576, 'MB')
