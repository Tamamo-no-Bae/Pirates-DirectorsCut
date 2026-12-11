"""Build the Venetian town-music family from one source track (venice/music_src/venice_theme.*).

Vanilla: per nation one piece, arranged per screen (TownMain/Tavern/Merchant/GovMansion/Shipwright,
all the same length so the game can cross-fade), plus a quieter 'settlement' arrangement (+7) and a
different 'poor town' piece (+11). Files: <Screen>-<NNN>.wav, IMA ADPCM, 22050 Hz stereo, align 1024.
Venice: 015 main, 016 settlement, 017 poor - made with ffmpeg filters so each screen differs like the
vanilla arrangements do (merchant bass-heavy, governor bright, ...). Lengths match per index.

The 4 sub-screens have no 005/006 files, so their variant count stops at 5 and the engine uses
index % count (vanilla bug: settlements/poor towns get other nations' tavern music). We fill 005/006
with copies of each screen's 000 (Indian/Jesuit towns have no such screens) so 007-017 are reachable.
usage: build_venice_music.py <work_dir> <out_dir> [--install]
"""
import sys, os, glob, shutil, subprocess
import imageio_ffmpeg
FF = imageio_ffmpeg.get_ffmpeg_exe()
work, out = sys.argv[1], sys.argv[2]
GAME_MUSIC = r"C:\Games\Sid Meier's Pirates\Assets\Sounds\carib\music"
src = glob.glob(os.path.join(work, 'venice', 'music_src', 'venice_theme.*'))[0]
os.makedirs(out, exist_ok=True)

SCREENS = {   # per-screen arrangement (ffmpeg filter), loosely matching the vanilla screen character
    'TownMain':       'volume=1.0',
    'TownTavern':     'lowpass=f=5500,aecho=0.8:0.6:45|80:0.25|0.15,volume=0.85',
    'TownMerchant':   'lowpass=f=1400,bass=g=6:f=120,volume=0.95',
    'TownGovMansion': 'highpass=f=350,treble=g=3,volume=0.75',
    'TownShipwright': 'highpass=f=150,lowpass=f=4500,aecho=0.8:0.5:30:0.2,volume=0.85',
}
CONTEXT = {   # index: filter applied before the screen filter
    15: '',                                              # town
    16: 'lowpass=f=3000,volume=0.6',                     # settlement: sparser/quieter
    17: None,                                            # poor town: see POOR (built with a filter graph)
}
POOR_TEMPO = 0.77   # vanilla poor pieces run at 0.71-0.82x their nation's main length
# poor town: same melody, slow and *subtly* discordant - slowed mix + a quiet copy detuned ~25 cents
# with a gentle wobble underneath, slightly darker top end
POOR = ('[0:a]atempo={t},asplit=2[a][b];'
        '[b]rubberband=pitch=0.9856,vibrato=f=0.5:d=0.12,volume=0.18[d];'
        '[a][d]amix=inputs=2:normalize=0,lowpass=f=2800,bass=g=2').format(t=POOR_TEMPO)
FADE = 'afade=t=in:d=0.02,areverse,afade=t=in:d=0.05,areverse'   # click-free loop points

def samples(path):
    r = subprocess.run([FF, '-v', 'error', '-i', path, '-f', 's16le', '-ac', '1', '-ar', '22050', '-'], capture_output=True, check=True)
    return len(r.stdout) // 2
SRC_N = samples(src)
def render(idx, screen):
    n = int(SRC_N / POOR_TEMPO) if idx == 17 else SRC_N    # identical length per index -> screens stay in sync
    trim = 'apad,atrim=end_sample=%d' % n
    tail = ','.join((SCREENS[screen], 'loudnorm=I=-19:TP=-2', 'aresample=22050', trim, FADE))
    graph = (POOR + ',' + tail) if idx == 17 else ('[0:a]' + ','.join(f for f in (CONTEXT[idx], tail) if f))
    dst = os.path.join(out, '%s-%03d.wav' % (screen, idx))
    subprocess.run([FF, '-v', 'error', '-y', '-i', src, '-filter_complex', graph, '-ar', '22050', '-ac', '2',
                    '-c:a', 'adpcm_ima_wav', '-block_size', '1024', dst], check=True)
    return dst

def check(path):
    import numpy as np
    r = subprocess.run([FF, '-v', 'error', '-i', path, '-f', 's16le', '-ac', '1', '-'], capture_output=True, check=True)
    x = np.frombuffer(r.stdout, np.int16) / 32768.0
    return 0.01 < float(np.sqrt((x ** 2).mean())) < 0.3
made = []
for i in CONTEXT:
    for scr in SCREENS:
        for attempt in range(3):
            f = render(i, scr)
            if check(f): break
            print('bad render, retrying', os.path.basename(f))
        else:
            sys.exit('could not render %s cleanly - nothing installed' % f)
        made.append(f)
print('built %d files in %s' % (len(made), out))
if '--install' in sys.argv:
    for screen in SCREENS:
        if screen == 'TownMain': continue
        for gap in (5, 6):
            g = os.path.join(GAME_MUSIC, '%s-%03d.wav' % (screen, gap))
            if not os.path.exists(g):
                shutil.copyfile(os.path.join(GAME_MUSIC, '%s-000.wav' % screen), g); print('gap fill', os.path.basename(g))
    for f in made: shutil.copyfile(f, os.path.join(GAME_MUSIC, os.path.basename(f)))
    print('installed to', GAME_MUSIC)
