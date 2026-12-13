"""Pack a test build of Sid Meier's Pirates: Director's Cut as a patch (no game exe is distributed).
  make_release.py [label]          -> release/Pirates_DirectorsCut_<label>.zip   (label default: today's date)
Contents:
  DirectorsCut/Install.bat, Uninstall.bat, directorscut.ps1   PowerShell installer (built into Windows)
  DirectorsCut/Pirates.exe.vpatch                          byte patch: GOG Pirates!.exe -> mod exe (MD5-checked both ways)
  DirectorsCut/files/Assets/...                            new files: Pak9.FPK, Venetian town music, Venetian governor voice
  DirectorsCut/README.txt
The installer refuses any exe that is not the GOG original (or already patched), keeps Pirates!.exe.directorscut-backup,
logs every file it adds (directorscut_installed.txt) and Uninstall restores the exe and deletes exactly those files.
Never packs backups, test files or saves."""
import hashlib, os, struct, sys, zipfile, datetime, glob

W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME = r"C:\Games\Sid Meier's Pirates"
ORIG = os.path.join(W, 'orig', 'Pirates.exe')
NEW = os.path.join(W, 'patched', 'Pirates!.exe')
label = sys.argv[1] if len(sys.argv) > 1 else datetime.date.today().isoformat()
out_dir = os.path.join(W, 'release'); os.makedirs(out_dir, exist_ok=True)
zip_path = os.path.join(out_dir, 'Pirates_DirectorsCut_%s.zip' % label)
md5 = lambda b: hashlib.md5(b).hexdigest()

# ---- Steam: same mod, applied in memory by the loader DLL (exe and Steam DRM untouched) ----
import subprocess
for cmd in (['build_exe.py', '--steam-layout'], ['make_steam_patch.py']):
    r = subprocess.run([sys.executable, os.path.join(W, 'tools', cmd[0])] + cmd[1:], capture_output=True, text=True)
    print('%-22s %s' % (cmd[0], (r.stdout.strip().splitlines() or [''])[-1][:100]))
    if r.returncode: print(r.stdout, r.stderr); sys.exit('Steam build failed')
STEAM_PATCH = os.path.join(W, 'patched', 'DirectorsCut_steam.dcpatch')
STEAM_DLL = os.path.join(W, 'tools', 'steam_loader', 'version.dll')        # tools/steam_loader/build.bat (MSVC x86)
assert os.path.getmtime(STEAM_DLL) >= os.path.getmtime(os.path.join(W, 'tools', 'steam_loader', 'version.c')), 'rebuild version.dll'
STEAM_EXE_MD5 = 'cef050ff333c51a08671a4ee5b06c07c'                           # Steam Pirates!.exe (v1.0.2 b30927, packed)

# ---- exe patch: header + records (u32 offset, u32 length, bytes) over the new image ----
o, n = open(ORIG, 'rb').read(), open(NEW, 'rb').read()
assert md5(o) == 'f327a6c2ab519473e64fd848a8e269b0', 'orig/Pirates.exe is not the GOG original'
assert md5(n) == md5(open(os.path.join(GAME, 'Pirates!.exe'), 'rb').read()), 'patched build differs from the installed exe'
import numpy as np                                # changed byte ranges, gaps < 16 merged
L = len(n); ob = np.frombuffer(o[:L] + bytes(max(0, L - len(o))), np.uint8); nb = np.frombuffer(n, np.uint8)
diff = ob != nb
if len(o) < L: diff[len(o):] = True
idx = np.flatnonzero(diff); recs = []
if len(idx):
    starts = [idx[0]]; ends = []
    for x, y in zip(idx[:-1], idx[1:]):
        if y - x > 16: ends.append(x + 1); starts.append(y)
    ends.append(idx[-1] + 1)
    recs = [(int(a_), n[a_:b_]) for a_, b_ in zip(starts, ends)]
patch = b'VPATCH1\0' + struct.pack('<II', len(o), len(n)) + bytes.fromhex(md5(o)) + bytes.fromhex(md5(n)) + \
        struct.pack('<I', len(recs)) + b''.join(struct.pack('<II', a, len(d)) + d for a, d in recs)
t = bytearray(o[:len(n)] + bytes(max(0, len(n) - len(o))))         # self-test the patch
for a, d in recs: t[a:a + len(d)] = d
assert bytes(t) == n
print('exe patch: %d records, %d bytes (exe %d -> %d)' % (len(recs), len(patch), len(o), len(n)))

# ---- new asset files (only files the mod adds; vanilla files are never replaced) ----
A = os.path.join(GAME, 'Assets')
assets = ['Pak9.FPK']
mus = r'Sounds\carib\music'
for f in sorted(os.listdir(os.path.join(A, mus))):
    stem, num = f.rsplit('-', 1)[0], f.rsplit('-', 1)[-1].split('.')[0]
    if stem in ('TownMain', 'TownTavern', 'TownMerchant', 'TownGovMansion', 'TownShipwright') and \
       (num in ('015', '016', '017') or (num in ('005', '006') and stem != 'TownMain')):
        assets.append(os.path.join(mus, f))
sp = r'Sounds\Governor\Speech'
assets += [os.path.join(sp, f) for f in sorted(os.listdir(os.path.join(A, sp))) if f.startswith('Gov') and f.endswith('-007.wav')]
assert len([a for a in assets if 'music' in a]) == 23 and len([a for a in assets if 'Speech' in a]) == 24, assets
for a in assets: assert not a.lower().endswith(('.orig', '.bak')) and 'backup' not in a.lower()

PS = r'''# Sid Meier's Pirates: Director's Cut - installer / uninstaller (Windows PowerShell 5+)
param([string]$Action = 'install', [string]$Game = '', [switch]$Elevated)
$ErrorActionPreference = 'Stop'
$ORIG = '%(om)s'; $NEW = '%(nm)s'; $STEAM = '%(sm)s'
function Find-Game {
    foreach ($c in @($Game, (Split-Path $PSScriptRoot -Parent), $PSScriptRoot)) {
        if ($c -and (Test-Path (Join-Path $c 'Pirates!.exe'))) { return (Resolve-Path $c).Path } }
    $c = Read-Host "Folder of Sid Meier's Pirates! (the one with Pirates!.exe)"
    if (-not (Test-Path (Join-Path $c 'Pirates!.exe'))) { throw "Pirates!.exe not found in $c" }
    return (Resolve-Path $c).Path }
function Get-Md5($p) { (Get-FileHash -Algorithm MD5 -LiteralPath $p).Hash.ToLower() }
$g = Find-Game; $exe = Join-Path $g 'Pirates!.exe'; $bak = "$exe.directorscut-backup"; $log = Join-Path $g 'directorscut_installed.txt'
if (Get-Process -Name 'Pirates!' -ErrorAction SilentlyContinue) { throw 'Close the game first.' }
try { [IO.File]::WriteAllText((Join-Path $g 'directorscut_write.tmp'), ''); Remove-Item (Join-Path $g 'directorscut_write.tmp') }
catch {                                                    # e.g. Steam under Program Files: ask Windows for admin rights
    if ($Elevated) { throw "No write access to $g" }
    Write-Host 'The game folder needs administrator rights - Windows will ask for permission.'
    Start-Process powershell -Verb RunAs -Wait -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" -Action $Action -Game `"$g`" -Elevated"
    return }
Write-Host "Game folder: $g"
if ($Action -eq 'uninstall') {
    if (Test-Path $log) { foreach ($f in Get-Content $log) { $p = Join-Path $g $f; if (Test-Path $p) { Remove-Item -LiteralPath $p } }; Remove-Item $log }
    if (Test-Path $bak) { Copy-Item -LiteralPath $bak $exe -Force; Remove-Item $bak; Write-Host 'Original Pirates!.exe restored.' }
    Write-Host "Sid Meier's Pirates: Director's Cut removed."; if ($Elevated) { Read-Host 'Press Enter' }; return }
$h = Get-Md5 $exe; $added = @()
if ($h -eq $STEAM) {
    # Steam: Pirates!.exe is NOT modified (Steam's DRM wrapper stays intact). The loader version.dll applies the mod
    # in memory when the game starts, after Steam's own check, and verifies every byte first.
    $dll = Join-Path $g 'version.dll'; $ours = Join-Path $PSScriptRoot 'steam\version.dll'
    $mine = (Test-Path $log) -and ((Get-Content $log) -contains 'version.dll')   # our own earlier install: update it
    if ((Test-Path $dll) -and -not $mine -and ((Get-Md5 $dll) -ne (Get-Md5 $ours))) { throw "A different version.dll is already in $g (another mod?). Nothing was changed." }
    foreach ($f in 'version.dll', 'DirectorsCut_steam.dcpatch') { Copy-Item -LiteralPath (Join-Path $PSScriptRoot "steam\$f") (Join-Path $g $f) -Force; $added += $f }
    Write-Host 'Steam version: loader installed (Pirates!.exe left unchanged).' }
elseif ($h -ne $ORIG -and $h -ne $NEW) { throw "This Pirates!.exe is not a supported version (MD5 $h): GOG or Steam v1.0.2 is required. Nothing was changed." }
elseif ($h -eq $ORIG) {
    Copy-Item -LiteralPath $exe $bak -Force
    $o = [IO.File]::ReadAllBytes($exe); $pb = [IO.File]::ReadAllBytes((Join-Path $PSScriptRoot 'Pirates.exe.vpatch'))
    $r = New-Object IO.BinaryReader (New-Object IO.MemoryStream (,$pb))
    if ([Text.Encoding]::ASCII.GetString($r.ReadBytes(8)) -ne "VPATCH1`0") { throw 'bad patch file' }
    $olen = $r.ReadUInt32(); $nlen = $r.ReadUInt32(); [void]$r.ReadBytes(32); $cnt = $r.ReadUInt32()
    $t = New-Object byte[] $nlen; [Array]::Copy($o, $t, [Math]::Min($olen, $nlen))
    for ($k = 0; $k -lt $cnt; $k++) { $a = $r.ReadUInt32(); $l = $r.ReadUInt32(); [Array]::Copy($r.ReadBytes($l), 0, $t, $a, $l) }
    [IO.File]::WriteAllBytes($exe, $t)
    if ((Get-Md5 $exe) -ne $NEW) { Copy-Item -LiteralPath $bak $exe -Force; throw 'Patched exe failed verification - original restored.' }
    Write-Host 'GOG version: Pirates!.exe patched (backup: Pirates!.exe.directorscut-backup).' }
else { Write-Host 'Pirates!.exe is already patched - refreshing the mod files.' }
$src = Join-Path $PSScriptRoot 'files'
Get-ChildItem -LiteralPath $src -Recurse -File | ForEach-Object {
    $rel = $_.FullName.Substring($src.Length + 1); $dst = Join-Path $g $rel
    New-Item -ItemType Directory -Force (Split-Path $dst) | Out-Null
    Copy-Item -LiteralPath $_.FullName $dst -Force; $added += $rel }
Set-Content -LiteralPath $log -Value $added
Write-Host ("Installed {0} mod files. Done - start a NEW game to get Venice and Bermuda." -f $added.Count)
if ($Elevated) { Read-Host 'Press Enter' }
''' % dict(om=md5(o), nm=md5(n), sm=STEAM_EXE_MD5)

BAT = '@echo off\r\npowershell -NoProfile -ExecutionPolicy Bypass -File "%%~dp0directorscut.ps1" %s\r\npause\r\n'

README = r'''Sid Meier's Pirates: Director's Cut - TEST BUILD %(label)s
==========================================================================
A mod for Sid Meier's Pirates! (2004), GOG and Steam versions.

A test build: most features have been played through, some are only lightly tested.
Please report crashes (with what you were doing) and anything that looks wrong.

REQUIREMENTS
  Sid Meier's Pirates! v1.0.2 from GOG or Steam. The installer recognises the exe and changes
  nothing if it is a different one (e.g. an old retail CD version).
    GOG:   Pirates!.exe MD5 f327a6c2ab519473e64fd848a8e269b0
    Steam: Pirates!.exe MD5 cef050ff333c51a08671a4ee5b06c07c

INSTALL
  1. Extract this zip INTO the game folder (the one containing Pirates!.exe), so you get
     <game>\DirectorsCut\Install.bat
     Steam: right-click the game in your library > Manage > Browse local files to find it.
  2. Close the game, run DirectorsCut\Install.bat.
     GOG:   it backs up Pirates!.exe (Pirates!.exe.directorscut-backup), patches it and verifies the result.
     Steam: Pirates!.exe is NOT changed (Steam's own protection stays intact). Instead a small loader,
            version.dll, plus DirectorsCut_steam.dcpatch go next to it; the loader applies the mod in
            memory each time the game starts, after Steam's own check, and checks every byte first
            (if anything does not match it says so and the game runs unmodified).
            Steam installs under Program Files, so Windows may ask for administrator permission.
     Both: the new files listed below are added. No original game file is overwritten.
  3. Start a NEW game. Venice, Bermuda and the new settlement rules are set up at game start;
     older saves load, but will not have them.

UNINSTALL
  Run DirectorsCut\Uninstall.bat: restores the original exe (GOG) and deletes exactly the files it added
  (listed in directorscut_installed.txt). Saves made with the mod may not work in the unmodded game.
  Steam: if you ever "verify integrity of game files", Steam leaves the added files alone; to remove the
  mod use Uninstall.bat (or delete version.dll and DirectorsCut_steam.dcpatch).

WHAT'S NEW
  Venice, a new power
    - Venice (crimson flag, coat of arms on the sails) is the 8th nation: towns, settlements, governors
      (Spanish voice), diplomacy, letters of marque, ranks, its own town music and its own ship, the Carrack.
    - Bermuda is a new major town (a Pirate or European capital, depending on the game).
  Indians, Jesuits, Pirates as full powers
    - Large Indian and Jesuit towns: chief/tavern/merchant/shipwright menus, Divide the Plunder,
      a new Indian port model, ranks and promotions; Indian chiefs from Baron up give lost-city map pieces.
    - Jesuit towns send Mail Runners; diplomacy and side missions for all 8 owners.
    - The unused pirate captain now leads major pirate towns that have no famous pirate in residence.
  Restored cut content
    - Land battles: artillery units, Indian allies when the Indians favour you, per-nation armies
      (Venetian crimson, Jesuit sky blue).
    - Boarding Platform, a 9th ship upgrade (fewer enemy crew, start the duel closer, like the pistol).
    - World events: plague (with a medicine-man escort mission), Spanish silver train, gold discoveries.
    - Rare settlement sieges by nations at war (and by Indians and Pirates), and famous pirate raids on rich towns.
    - Waterfalls as a walking-ashore landmark; parrot and dolphin flocks (very rare); Bermuda Piratepedia entry.
  Villains
    - A pool of invented evil foreigners (rotating per map piece) and kidnapper variants, nation-appropriate
      ships and hideouts.
  Fixes and quality of life
    - Crash in Indian-owned major towns fixed; Shrunken Head / Golden Cross fixed (and they grant favour).
    - Borderless window with 4:3 pillarbox.
    - Many smaller fixes (tavern upgrade rumour, flags, labels, ...).

CHANGES IN 2026-12-13
  - Crash fixed: asking a bartender for news could crash the game while raiders were gathering against a nearby
    town (the planned raid was taken for a delivery mission).

CHANGES IN 2026-12-12
  - Venice has its own small flag on the map, ship routes, the battle title and the log (it showed crossed swords).
  - Boarding with two pistols and the Boarding Platform on the deck with stairs: the fight now starts below the
    stairs (the enemy captain no longer floats over the stairwell).

NEW FILES (all inside Assets\)
  Pak9.FPK                                 all new models/textures/animations (loaded automatically)
  Sounds\carib\music\Town*-015..017.wav    Venetian town music (town, settlement, poor town)
  Sounds\carib\music\Town*-005/006.wav     copies of each screen's track 000 (fixes vanilla music indexing)
  Sounds\Governor\Speech\Gov*-007.wav      Venetian governor = Spanish governor lines

REUSED / REPLACEMENT ASSETS (Pak9.FPK)
  Venetian governor: French governor model, red-coat recolour.  Venetian/Jesuit armies: French/Spanish
  recolours.  Venetian daughters: recoloured textures.  Carrack: early unused hull/sail models + galleon rig.
  Large Indian port: composed from the town, mission, temple-ruin and village models.  Pirate-town captain:
  unused pirate_captain model on the first mate's seated animations, knife from the first mate.
  Boarding Platform button: chain-shot button model with the unused Boarding Platform icon.
  Villain variants: recoloured villain skins.

KNOWN ISSUES / NOT YET TESTED
  - Settlement sieges, famous pirate raids, the waterfall and the Boarding Platform in a boarding fight
    have had little or no play-testing.
  - Walking ashore next to a large Indian port: the town model may sit slightly above or below the terrain.

CREDITS
  Venetian town theme: "Uncharted Waters Online".
  Sid Meier's Pirates! (c) Firaxis Games / 2K. This mod ships no game executable, only a patch.
''' % dict(label=label)

with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as z:
    z.writestr('DirectorsCut/Pirates.exe.vpatch', patch)
    z.writestr('DirectorsCut/directorscut.ps1', PS.replace('\n', '\r\n'))
    z.writestr('DirectorsCut/Install.bat', BAT % 'install')
    z.writestr('DirectorsCut/Uninstall.bat', BAT % 'uninstall')
    z.writestr('DirectorsCut/README.txt', README.replace('\n', '\r\n'))
    z.write(STEAM_DLL, 'DirectorsCut/steam/version.dll')
    z.write(STEAM_PATCH, 'DirectorsCut/steam/DirectorsCut_steam.dcpatch')
    for a in assets:
        z.write(os.path.join(A, a), 'DirectorsCut/files/Assets/' + a.replace('\\', '/'))
print(zip_path, os.path.getsize(zip_path), 'bytes,', len(assets), 'asset files')
