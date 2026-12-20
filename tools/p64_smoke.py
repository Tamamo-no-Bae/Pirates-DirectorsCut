"""Headless smoke test of a Pirates64 build: hidden window, scripted input, own run folder and saves; ends itself.
  p64_smoke.py <name> <script file> [--save <savegame>] [--seconds N] [--args "..."] [--fresh] [--exe path]
Runs a copy in smoketest/p64smoke (Assets/custom are junctions to Pirates64_data). Saves go to My Games/p64smoke, never
the player's folder. Output: smoketest/p64smoke/*.bmp -> smoketest/<name>_*.png, debugger lines, crash reports."""
import sys, os, subprocess, shutil, glob, time, threading, ctypes as C, argparse
from ctypes import wintypes as W
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); P = os.path.join(R, 'Pirates64')
ap = argparse.ArgumentParser(); ap.add_argument('name'); ap.add_argument('script'); ap.add_argument('--save')
ap.add_argument('--seconds', type=int, default=90); ap.add_argument('--args', default=''); ap.add_argument('--fresh', action='store_true')
ap.add_argument('--config', default=''); ap.add_argument('--build', default='', help='folder with pirates64.exe and its DLLs (default: the dev build)'); a = ap.parse_args()
B = a.build or os.path.join(P, 'build', 'msbuild', 'x64', 'Release'); run = os.path.join(R, 'smoketest', 'p64smoke'); os.makedirs(run, exist_ok=True)
for f in ['pirates64.exe', 'pirates64.pdb'] + [os.path.basename(x) for x in glob.glob(B + '/*.dll')]:
    shutil.copy2(os.path.join(B, f), run)
shutil.copytree(os.path.join(B, 'miles9'), os.path.join(run, 'miles9'), dirs_exist_ok=True)
for j in ('Assets', 'custom'):
    if not os.path.exists(os.path.join(run, j)):
        subprocess.run(['cmd', '/c', 'mklink', '/J', os.path.join(run, j), os.path.join(R, 'Pirates64_data', j)], check=True, capture_output=True)
shutil.copytree(os.path.join(P, 'dist', 'pirates64_assets'), os.path.join(run, 'pirates64_assets'), dirs_exist_ok=True)
for f in glob.glob(run + '/*.bmp') + glob.glob(run + '/*crash*'): os.remove(f)
if not a.fresh:
    open(os.path.join(run, 'Config.ini'), 'w').write('[User Settings]\nFullScreen=0\nWindowWidth=1280\nWindowHeight=720\nSkipIntro=1\nSkipMovie=1\nRemarks=1\n'
        'MasterVolume=0\n[Modern]\nWindowMode=0\nClipCursor=0\nRegisterSaveFiles=0\nCreateShortcuts=0\n[Cheats]\nEnabled=1\n' + a.config.replace('\\n', '\n'))
args = ['/headlesstest', '/script=script.txt'] + a.args.split()
if a.save: shutil.copy2(a.save, os.path.join(run, 'test.pirates_savegame')); args.append('/FXSLOAD="%s"' % os.path.join(run, 'test.pirates_savegame'))
shutil.copy2(a.script, os.path.join(run, 'script.txt'))
# debugger output (DBWIN)
k = C.WinDLL('kernel32', use_last_error=True); k.CreateEventW.restype = k.CreateFileMappingW.restype = W.HANDLE; k.MapViewOfFile.restype = C.c_void_p
k.SetEvent.argtypes = [W.HANDLE]; k.WaitForSingleObject.argtypes = [W.HANDLE, W.DWORD]; k.MapViewOfFile.argtypes = [W.HANDLE, W.DWORD, W.DWORD, W.DWORD, C.c_size_t]
k.CreateFileMappingW.argtypes = [W.HANDLE, C.c_void_p, W.DWORD, W.DWORD, W.DWORD, W.LPCWSTR]
br = k.CreateEventW(None, False, False, 'DBWIN_BUFFER_READY'); dr = k.CreateEventW(None, False, False, 'DBWIN_DATA_READY')
m = k.MapViewOfFile(k.CreateFileMappingW(W.HANDLE(-1), None, 4, 0, 4096, 'DBWIN_BUFFER'), 4, 0, 0, 0); out = []; stop = [0]; pid = [0]
def listen():
    k.SetEvent(br)
    while not stop[0]:
        if k.WaitForSingleObject(dr, 200) == 0:
            if C.cast(m, C.POINTER(W.DWORD))[0] == pid[0]: out.append(C.string_at(m + 4).decode('latin1').rstrip())
            k.SetEvent(br)
t = threading.Thread(target=listen); t.start()
p = subprocess.Popen('"%s" %s' % (os.path.join(run, 'pirates64.exe'), ' '.join(args)), cwd=run); pid[0] = p.pid; t0 = time.time()
# the hidden window is never activated, and an inactive game ignores input: tell it (only it) that it is active
u = C.WinDLL('user32'); cb = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
seen = set()
def activate():
    for _ in range(40):
        time.sleep(.5); hit = []
        def each(h, l):
            q = W.DWORD(); u.GetWindowThreadProcessId(h, C.byref(q)); n = C.create_unicode_buffer(128); u.GetClassNameW(h, n, 128)
            if q.value == p.pid and 'IME' not in n.value: hit.append(h); seen.add(n.value)
            return True
        u.EnumWindows(cb(each), 0)
        if hit and time.time() - t0 > 4:
            for h in hit: u.PostMessageW(W.HWND(h), 0x1C, 1, 0); u.PostMessageW(W.HWND(h), 0x06, 1, 0)
            return
threading.Thread(target=activate, daemon=True).start()
try: code = p.wait(a.seconds)
except subprocess.TimeoutExpired: p.kill(); p.wait(); code = 'KILLED after %d s' % a.seconds
time.sleep(.4); stop[0] = 1; t.join()
open(os.path.join(R, 'smoketest', a.name + '.log'), 'w', encoding='utf-8').write('\n'.join(out))
print('windows', sorted(seen)); print('exit', code, '%.0f s' % (time.time() - t0), len(out), 'debug lines')
from PIL import Image
for f in sorted(glob.glob(run + '/*.bmp')):
    o = os.path.join(R, 'smoketest', '%s_%s.png' % (a.name, os.path.basename(f)[:-4])); Image.open(f).save(o); print(o)
for f in glob.glob(run + '/*crash*.txt'): print('CRASH', f); print(open(f, errors='replace').read()[:2500])
for l in out:
    if 'cmd>' in l or 'rror' in l: print(l[:200])
