"""Venetian governor voice (2026-11-24): the governor scene loads one speech take per line, <Line>-<nation:03d>.wav
(Sounds/Governor/Speech; vanilla has -000..-003 = Spain, England, France, Holland). Venice is owner 7, so its
governor had no files and stayed silent. This copies every Spanish governor line Gov*-000.wav to Gov*-007.wav.
  venice_voices.py [game_dir]        (default C:\\Games\\Sid Meier's Pirates)
Daughter lines (Dau*) are indexed by beauty, not nation, and are left alone."""
import os, shutil, sys
game = sys.argv[1] if len(sys.argv) > 1 else r"C:\Games\Sid Meier's Pirates"
sp = os.path.join(game, 'Assets', 'Sounds', 'Governor', 'Speech')
n = 0
for f in sorted(os.listdir(sp)):
    if f.startswith('Gov') and f.endswith('-000.wav'):
        dst = os.path.join(sp, f[:-8] + '-007.wav')
        if not os.path.exists(dst):
            shutil.copy2(os.path.join(sp, f), dst); n += 1
print('copied', n, 'Spanish governor lines to -007 in', sp)
