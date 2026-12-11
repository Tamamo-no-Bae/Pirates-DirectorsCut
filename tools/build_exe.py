"""Build patched\\Pirates!.exe from orig\\Pirates.exe with the full patch chain.
Stops on the first failing step (nothing is written to the game folder unless --install).
usage: build_exe.py [--install] | --steam-layout
"""
import subprocess, sys, os, shutil, filecmp
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = os.path.join(W, 'tools'); ORIG = os.path.join(W, 'orig', 'Pirates.exe')
OUT = os.path.join(W, 'patched', 'Pirates!.exe'); GAME = r"C:\Games\Sid Meier's Pirates\Pirates!.exe"
CHAIN = ['patch_jesuit_mailrunner.py', 'patch_indian_town_crash.py', 'patch_borderless.py',
         'patch_pillarbox.py', 'patch_venice.py', 'patch_venice_tables.py', 'patch_bounds.py']
STEAM = '--steam-layout' in sys.argv             # .pmod at 0x38000000 (after an empty filler); input for make_steam_patch.py
if STEAM: OUT = os.path.join(W, 'patched', 'Pirates_steamlayout.exe')
env = dict(os.environ, **({'PMOD_PAD': '0x3770F000'} if STEAM else {}))   # .pmod at 0x38000000: low addresses after the image hold the heap
src = ORIG
for step in CHAIN:
    r = subprocess.run([sys.executable, os.path.join(T, step), src, OUT], capture_output=True, text=True, env=env)
    print('%-28s %s' % (step, (r.stdout.strip().splitlines() or [''])[-1][:110]))
    if r.returncode:
        print(r.stderr); sys.exit('FAILED at %s - nothing installed' % step)
    src = OUT
if '--install' in sys.argv and not STEAM:
    shutil.copyfile(OUT, GAME)
    assert filecmp.cmp(OUT, GAME, shallow=False)
    print('installed ->', GAME)
